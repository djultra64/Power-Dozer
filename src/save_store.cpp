#include "save_store.h"
#include "atomic_file.h"
#include "blast_save_format.h"
#include <algorithm>
#include <fstream>
#include <stdexcept>

namespace bc {
namespace {
namespace fs=std::filesystem;
using CheckedImage=std::array<uint8_t,524>;
constexpr std::array<uint8_t,4> magic={'B','C','E','P'};
constexpr char invalid_progress[]="Progress and backup are invalid; restore a valid EEPROM save";
uint32_t get32(const uint8_t* p){return uint32_t(p[0])|uint32_t(p[1])<<8|uint32_t(p[2])<<16|uint32_t(p[3])<<24;}
void put32(uint8_t* p,uint32_t n){for(unsigned i=0;i<4;i++)p[i]=uint8_t(n>>(8*i));}
uint32_t crc(const SaveStore::Image& image){
 uint32_t value=~0u;
 for(auto byte:image){value^=byte;for(unsigned bit=0;bit<8;bit++)value=(value>>1)^(0xEDB88320u&uint32_t(-int32_t(value&1)));}
 return ~value;
}
bool in_progress(const SaveStore::Image& image){
 return std::equal(blast_save_in_progress.begin(),blast_save_in_progress.end(),
                   image.begin()+blast_eeprom_marker_offset);
}
bool read_valid(const fs::path& path,SaveStore::Image& out){
 std::ifstream file(path,std::ios::binary);if(!file)return false;
 std::array<uint8_t,525> bytes{};
 file.read(reinterpret_cast<char*>(bytes.data()),bytes.size());
 const auto size=file.gcount();
 if(file.bad())return false;
 const bool checked=std::equal(magic.begin(),magic.end(),bytes.begin());
 if(size==512&&!checked){
  std::copy_n(bytes.begin(),512,out.begin());
  return true;
 }
 if(size!=524||!std::equal(magic.begin(),magic.end(),bytes.begin())||get32(bytes.data()+4)!=1)return false;
 SaveStore::Image candidate{};std::copy_n(bytes.begin()+12,512,candidate.begin());
 if(get32(bytes.data()+8)!=crc(candidate))return false;
 out=candidate;return true;
}
CheckedImage encode(const SaveStore::Image& image){
 CheckedImage bytes{};std::copy(magic.begin(),magic.end(),bytes.begin());
 put32(bytes.data()+4,1);put32(bytes.data()+8,crc(image));
 std::copy(image.begin(),image.end(),bytes.begin()+12);return bytes;
}

}
SaveStore::Image SaveStore::load() const {
 const auto backup=fs::path(path_).concat(".bak");
 Image primary{},previous{};
 const bool primary_valid=read_valid(path_,primary);
 if(primary_valid&&!in_progress(primary))return primary;
 const bool backup_valid=read_valid(backup,previous);
 if(backup_valid&&!in_progress(previous))return previous;
 // Older releases saved intermediate images and could leave no complete copy.
 if(primary_valid)return primary;
 if(backup_valid)return previous;
 if(fs::exists(path_)||fs::exists(backup))throw std::runtime_error(invalid_progress);
 return {};
}
void SaveStore::save(const Image& image) const {
 const auto backup=fs::path(path_).concat(".bak");
 Image previous{};
 const bool primary_valid=read_valid(path_,previous);
 const bool fresh=!primary_valid&&!fs::exists(path_)&&!fs::exists(backup);
 if(!primary_valid&&!fresh&&!read_valid(backup,previous))
  throw std::runtime_error(invalid_progress);

 auto directory=path_.parent_path();if(directory.empty())directory=".";
 fs::create_directories(directory);
 // Preserve the last committed image while the guest writes a new save.
 // Seed an empty backup if its first save starts with the pending marker.
 if((primary_valid&&!in_progress(previous))||(fresh&&in_progress(image)))
  atomic_write_file(backup,encode(previous));
 atomic_write_file(path_,encode(image));
}
}
