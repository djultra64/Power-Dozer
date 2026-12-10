#pragma once
#include <array>
#include <cstdint>
#include <filesystem>

namespace bc {
// Loads checksummed images and legacy 512-byte saves, favoring completed progress.
// Guest intermediate writes reach disk while the last committed image stays recoverable.
class SaveStore {
 std::filesystem::path path_;
public:
 using Image=std::array<uint8_t,512>;
 explicit SaveStore(std::filesystem::path path):path_(std::move(path)){}
 Image load() const;
 void save(const Image& image) const;
};
}
