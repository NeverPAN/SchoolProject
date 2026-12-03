#include "colmap/mvs/patch_match.h"
#include "colmap/mvs/workspace.h"

#include <glog/logging.h>
#include <charconv>
#include <iostream>
#include <string_view>

int main(int argc, char** argv) {
  if (argc == 2 && std::string_view(argv[1]) == "--version") {
    std::cout << "schoolproject-ncc-pair/1 colmap=3.13.0 engine_sha256="
              << SCHOOLPROJECT_COLMAP_SHA256 << '\n';
    return 0;
  }
  if (argc != 5 || std::string_view(argv[1]) != "reconstruct") {
    std::cerr << "Usage: colmap-ncc-pair reconstruct WORKSPACE GPU_INDEX MAX_IMAGE_SIZE\n";
    return 2;
  }
  const std::string_view size(argv[4]);
  int max_image_size = 0;
  const auto parsed = std::from_chars(size.data(), size.data() + size.size(), max_image_size);
  if (parsed.ec != std::errc{} || parsed.ptr != size.data() + size.size() ||
      max_image_size < 1 || max_image_size > 3000) {
    std::cerr << "MAX_IMAGE_SIZE must be between 1 and 3000\n";
    return 2;
  }
  google::InitGoogleLogging(argv[0]);
  FLAGS_logtostderr = true;
  colmap::mvs::PatchMatchOptions options;
  options.gpu_index = argv[3];
  options.max_image_size = max_image_size;
  options.num_iterations = 3;
  options.geom_consistency = true;
  options.filter = true;
  colmap::mvs::PatchMatchController controller(options, argv[2], "COLMAP", "");
  controller.Run();
}
