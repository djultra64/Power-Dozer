#include "wav_capture.h"
#include <array>
#include <chrono>
#include <fstream>
#include <iterator>
#include <stdexcept>
#include <string>

namespace fs=std::filesystem;

static std::string read(const fs::path& path){
 std::ifstream input(path,std::ios::binary);
 return {std::istreambuf_iterator<char>(input),{}};
}

static void check(bool result,const char* message){
 if(!result)throw std::runtime_error(message);
}

int main(){
 const auto root=fs::temp_directory_path()/("Power Dozer WAV "+std::to_string(std::chrono::steady_clock::now().time_since_epoch().count()));
 fs::create_directory(root);
 try{
  const auto path=root/fs::path(u8"capture 漢字.wav");
  {
   WavCapture capture(path);
   capture.finish();
  }
  auto empty=read(path);
  check(empty.size()==44&&empty.substr(0,4)=="RIFF"&&empty.substr(40)==std::string(4,'\0'),"valid empty WAV");
  bool refused=false;
  try{WavCapture collision(path);}catch(const std::exception&){refused=true;}
  check(refused&&read(path)==empty,"existing WAV must survive");
  const auto recorded=root/"normal.wav";
  {
   WavCapture capture(recorded);
   capture.set_rate(24000);
   const std::array<int16_t,2> stereo{256,-256};
   capture.append(stereo);
   capture.set_rate(44100);
  }
  const auto audio=read(recorded);
  check(audio.size()==48&&audio.substr(24,4)==std::string("\xc0\x5d\0\0",4),"capture retains actual first sample rate");
  check(audio.substr(40)==std::string("\4\0\0\0\0\1\0\xff",8),"WAV contains one stereo frame");
  fs::remove_all(root);
 }catch(...){fs::remove_all(root);throw;}
}
