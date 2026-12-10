#include "pi_dma.h"

#include <algorithm>
#include <array>
#include <cstdint>
#include <cstdio>
#include <random>
#include <vector>

int main() {
    const std::array<std::size_t, 12> lengths{0, 1, 2, 3, 4, 7, 8, 15, 16, 64, 4096, 262144};
    std::vector<std::uint8_t> rom(lengths.back() + 8);
    std::mt19937 random{1729};
    std::generate(rom.begin(), rom.end(), [&] { return static_cast<std::uint8_t>(random()); });

    for (auto length : lengths) {
        for (std::size_t device = 0; device < 8; ++device) {
            for (std::size_t destination = 0; destination < 8; ++destination) {
                const std::size_t capacity = (destination + length + 3) & ~std::size_t{3};
                std::vector<std::uint8_t> expected(capacity, 0xa5);
                auto actual = expected;
                for (std::size_t i = 0; i < length; ++i) {
                    expected[(destination + i) ^ 3] = rom[device + i];
                }
                bc::copy_pi_dma(actual.data(), destination, rom.data() + device, length);
                if (actual != expected) {
                    std::fprintf(stderr, "PI DMA mismatch (source %zu, destination %zu, length %zu)\n",
                                 device, destination, length);
                    return 1;
                }
            }
        }
    }
}
