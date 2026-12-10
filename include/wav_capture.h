#pragma once
#include <cerrno>
#include <cstdint>
#include <cstdio>
#include <filesystem>
#include <memory>
#include <span>
#include <stdexcept>
#include <system_error>

class WavCapture {
    struct CloseFile {
        void operator()(std::FILE* file) const noexcept { std::fclose(file); }
    };
    std::unique_ptr<std::FILE, CloseFile> stream_;
    uint32_t bytes_ = 0;
    uint32_t rate_ = 22050; // Header for a capture that ends before audio starts.

    static std::FILE* open_new(const std::filesystem::path& path) {
#ifdef _WIN32
        std::FILE* file = nullptr;
        const int error = _wfopen_s(&file, path.c_str(), L"wbx");
#else
        auto* file = std::fopen(path.c_str(), "wbx");
        const int error = errno;
#endif
        if (!file)
            throw std::system_error(error, std::generic_category(), "Cannot create capture file");
        return file;
    }

    void seek(long offset, int origin) {
#ifdef _WIN32
        const int result = _fseeki64(stream_.get(), offset, origin);
#else
        const int result = std::fseek(stream_.get(), offset, origin);
#endif
        if (result != 0) throw std::runtime_error("Cannot seek in capture file");
    }

    void tag(const char (&text)[5]) {
        if (std::fwrite(text, 1, 4, stream_.get()) != 4)
            throw std::runtime_error("Cannot write capture header");
    }
    void u16(uint16_t value) {
        if (std::fputc(value & 255, stream_.get()) == EOF ||
            std::fputc(value >> 8, stream_.get()) == EOF)
            throw std::runtime_error("Cannot write capture data");
    }
    void u32(uint32_t value) { u16(value & 65535); u16(value >> 16); }
    void flush() {
        if (std::fflush(stream_.get()) != 0) throw std::runtime_error("Cannot flush capture file");
    }

public:
    explicit WavCapture(const std::filesystem::path& path) : stream_(open_new(path)) {
        tag("RIFF"); u32(36); tag("WAVE"); tag("fmt ");
        u32(16); u16(1); u16(2); u32(rate_); u32(rate_ * 4); u16(4); u16(16);
        tag("data"); u32(0);
        flush();
    }

    void set_rate(uint32_t hz) {
        if (bytes_ != 0 || hz == 0 || hz == rate_) return;
        seek(24, SEEK_SET);
        u32(hz);
        u32(hz * 4);
        seek(0, SEEK_END);
        rate_ = hz;
    }

    void append(std::span<const int16_t> samples) {
        if (samples.size() > (UINT32_MAX - 36ull - bytes_) / 2)
            throw std::runtime_error("WAV capture exceeds RIFF size limit");
        for (auto sample : samples) u16(static_cast<uint16_t>(sample));
        bytes_ += static_cast<uint32_t>(samples.size() * 2);
        finish(); // Keep the capture readable if another prototype subsystem aborts.
    }

    void finish() {
        seek(4, SEEK_SET); u32(bytes_ + 36);
        seek(40, SEEK_SET); u32(bytes_);
        seek(0, SEEK_END);
        flush();
    }
};
