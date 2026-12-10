#pragma once

#include <cstddef>
#include <cstdint>
#include <cstring>

namespace bc {

// RDRAM stores each guest word with its four byte positions reversed.
inline void copy_pi_dma(std::uint8_t* rdram, std::size_t destination,
                        const std::uint8_t* source, std::size_t size) {
    while (size && (destination & 3)) {
        rdram[destination ^ 3] = *source++;
        ++destination;
        --size;
    }

    const std::size_t word_bytes = size & ~std::size_t{3};
    for (std::size_t i = 0; i < word_bytes; i += 4) {
        std::uint32_t word;
        std::memcpy(&word, source + i, sizeof word);
        word = (word >> 24)
             | ((word >> 8) & 0x0000ff00)
             | ((word << 8) & 0x00ff0000)
             | (word << 24);
        std::memcpy(rdram + destination + i, &word, sizeof word);
    }

    for (std::size_t i = word_bytes; i < size; ++i) {
        rdram[(destination + i) ^ 3] = source[i];
    }
}

} // namespace bc
