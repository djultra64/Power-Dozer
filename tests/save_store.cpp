#include "save_store.h"
#include "blast_save_format.h"
#include <algorithm>
#include <array>
#include <cstdlib>
#include <filesystem>
#include <fstream>
#include <iostream>
#include <stdexcept>
#include <unistd.h>
namespace fs=std::filesystem;
void check(bool value,const char* what){if(!value)throw std::runtime_error(what);}
void write(const fs::path& path,const std::string& bytes){std::ofstream f(path,std::ios::binary);f.write(bytes.data(),bytes.size());}
bool rejects(bc::SaveStore& store){try{store.load();return false;}catch(const std::runtime_error&){return true;}}
void stamp(bc::SaveStore::Image& image,const std::array<uint8_t,8>& marker){
 std::copy(marker.begin(),marker.end(),image.begin()+bc::blast_eeprom_marker_offset);
}
void test_interrupted_eeprom_writes(const fs::path& root){
 auto path=root/"transaction/eeprom.bin";auto backup=fs::path(path).concat(".bak");
 bc::SaveStore store(path);
 bc::SaveStore::Image complete{};
 complete[0]='A';stamp(complete,bc::blast_save_complete);
 auto pending=complete;stamp(pending,bc::blast_save_in_progress);

 // A fresh save may be interrupted before its first completion.
 store.save(pending);
 check(store.load()==bc::SaveStore::Image{},"interrupted first save loads the blank baseline");
 store.save(complete);
 check(store.load()==complete,"first complete save takes priority");

 // Every guest write reaches disk while the previous progress stays recoverable.
 store.save(pending);
 pending[0]='B';store.save(pending);
 pending[256]=55;store.save(pending);
 check(store.load()==complete,"intermediate writes resolve to the last complete image");
 {
  std::ifstream primary(path,std::ios::binary);
  primary.seekg(12+256);
  check(primary.get()==55,"intermediate writes are persisted immediately");
 }
 auto newest=pending;stamp(newest,bc::blast_save_complete);store.save(newest);
 check(store.load()==newest,"completed transaction loads the new save");
 write(path,"corrupt");
 check(store.load()==complete,"previous completed transaction survives primary corruption");
 store.save(pending);
 check(store.load()==complete,"recovery preserves the backup through a new intermediate write");
 write(backup,"corrupt");
 check(store.load()==pending,"older unfinished primary remains readable without a valid backup");
 store.save(newest);
 check(store.load()==newest,"completing recovered progress heals the primary");
 write(path,"corrupt");
 check(rejects(store),"transaction never rotates intermediate progress over the invalid backup");
}
void test_legacy_eeprom_survives_incomplete_transaction(const fs::path& root){
 auto directory=root/"legacy-transaction";fs::create_directories(directory);
 auto path=directory/"eeprom.bin";
 bc::SaveStore store(path);bc::SaveStore::Image legacy{};
 legacy[0]='A';write(path,{reinterpret_cast<const char*>(legacy.data()),legacy.size()});
 auto pending=legacy;stamp(pending,bc::blast_save_in_progress);store.save(pending);
 pending[0]='B';store.save(pending);
 check(store.load()==legacy,"unmarked legacy progress survives interrupted writes");
 write(path,"corrupt");
 check(store.load()==legacy,"backup restores unmarked legacy progress after corruption");
}
void test_old_interrupted_images_are_readable(const fs::path& root){
 bc::SaveStore::Image pending{};
 pending[0]='A';stamp(pending,bc::blast_save_in_progress);
 auto completed=pending;stamp(completed,bc::blast_save_complete);
 const std::string bytes(reinterpret_cast<const char*>(pending.data()),pending.size());
 for(bool backup_only:{false,true}){
  auto directory=root/(backup_only?"legacy-backup-only":"legacy-primary-only");
  fs::create_directories(directory);
  auto path=directory/"eeprom.bin";auto backup=fs::path(path).concat(".bak");
  write(backup_only?backup:path,bytes);
  bc::SaveStore store(path);
  check(store.load()==pending,"legacy intermediate-only installation loads");
  store.save(completed);
  check(store.load()==completed,"next completed guest write heals old interrupted installation");
  if(backup_only){
   write(path,"corrupt");
   check(store.load()==pending,"old intermediate backup survived the completed write");
  }else{
   check(!fs::exists(backup),"old intermediate primary was not promoted to backup");
  }
 }
}
int main(){
 char directory[]="/tmp/blastcorps-save-test-XXXXXX";
 auto* created=mkdtemp(directory);check(created,"temporary directory");
 fs::path root=created;
 try{
  std::array<uint8_t,512> zero{},a{},b{};a[17]=123;b[511]=45;
  bc::SaveStore fresh(root/"fresh/eeprom.bin");
  check(fresh.load()==zero,"new game starts empty");
  fresh.save(a);check(fresh.load()==a,"restart reloads complete progress");
  fresh.save(b);check(fresh.load()==b,"latest progress wins");
  fs::resize_file(root/"fresh/eeprom.bin",512);
  check(fresh.load()==a,"a checked image truncated to legacy length is not imported as raw");
  fresh.save(b);
  write(root/"fresh/eeprom.bin","truncated");
  check(fresh.load()==a,"damaged primary recovers previous progress");
  fresh.save(b);check(fresh.load()==b,"saving after recovery succeeds");
  write(root/"fresh/eeprom.bin","broken");write(root/"fresh/eeprom.bin.bak","broken too");
  check(rejects(fresh),"damaged primary and backup never reset progress");
  bool refused=false;try{fresh.save(zero);}catch(const std::runtime_error&){refused=true;}
  check(refused&&fs::file_size(root/"fresh/eeprom.bin")==6,"cannot overwrite unrecoverable progress");
  bc::SaveStore legacy(root/"legacy.bin");
  write(root/"legacy.bin",std::string(reinterpret_cast<const char*>(a.data()),a.size()));
  check(legacy.load()==a,"existing raw progress remains loadable");
  legacy.save(b);check(legacy.load()==b&&fs::file_size(root/"legacy.bin")==524,"legacy migrates on write");
  {std::ofstream f(root/"legacy.bin",std::ios::binary|std::ios::app);f.put('x');}
  check(legacy.load()==a,"extra bytes rejected, valid backup restored");
  fs::remove(root/"legacy.bin.bak");check(rejects(legacy),"extra bytes without backup are an error");
  bc::SaveStore one(root/"one/eeprom.bin"),two(root/"two/eeprom.bin");
  one.save(a);two.save(b);check(one.load()==a&&two.load()==b,"independent installations remain isolated");
  // Interrupted temporary writes cannot replace the last committed primary.
  write(root/"one/eeprom.bin.tmp.abandoned","partial");
  check(one.load()==a,"interrupted temporary write is ignored");
  auto image=root/"two/eeprom.bin";
  {std::fstream f(image,std::ios::binary|std::ios::in|std::ios::out);f.seekp(12+511);f.put(char(46));}
  check(rejects(two),"checksum rejects modified payload");
  test_interrupted_eeprom_writes(root);
  test_legacy_eeprom_survives_incomplete_transaction(root);
  test_old_interrupted_images_are_readable(root);
  fs::remove_all(root);
  std::cout<<"Save persistence, recovery, migration and isolation passed\n";
 }catch(...){fs::remove_all(root);throw;}
}
