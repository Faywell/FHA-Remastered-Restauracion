#pragma once

#include <filesystem>
#include <functional>
#include <span>

namespace fate {
struct Archivo {
    std::filesystem::path ruta;
    std::span<const unsigned char> diferencia;
};

enum class Operacion { aplicar, reinstalar, restaurar };
using Avance = std::function<void(int, const wchar_t*)>;

bool carpetaDelJuego(const std::filesystem::path& carpeta);
bool parcheInstalado(const std::filesystem::path& juego, std::span<const Archivo> archivos);

// Devuelve cuántos archivos cambiaron. Una ejecución repetida es válida.
std::size_t ejecutar(const std::filesystem::path& juego, std::span<const Archivo> archivos,
                     Operacion operacion, const Avance& informar = {});
}
