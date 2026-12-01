// Dispatch the exact PoissonRecon and SurfaceTrimmer from the COLMAP build.
#include <cstdlib>
#include <cstring>
#include <iostream>

int PoissonRecon(int argc, char** argv);
int SurfaceTrimmer(int argc, char** argv);

int main(int argc, char** argv) {
    if (argc == 2 && std::strcmp(argv[1], "--version") == 0) {
        std::cout << "schoolproject-poisson-helper/1 colmap=3.13.0 engine_sha256="
                  << SCHOOLPROJECT_COLMAP_SHA256 << '\n';
        return EXIT_SUCCESS;
    }
    if (argc < 3) {
        std::cerr << "usage: colmap-poisson-helper {reconstruct|trim} [options]\n";
        return EXIT_FAILURE;
    }
    if (std::strcmp(argv[1], "reconstruct") == 0) {
        return PoissonRecon(argc - 1, argv + 1);
    }
    if (std::strcmp(argv[1], "trim") == 0) {
        return SurfaceTrimmer(argc - 1, argv + 1);
    }
    std::cerr << "unknown operation\n";
    return EXIT_FAILURE;
}
