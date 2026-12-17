#define NOMINMAX
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <bcrypt.h>

#include "motor_instalador.hpp"

#include <algorithm>
#include <array>
#include <atomic>
#include <cstdint>
#include <cstring>
#include <limits>
#include <optional>
#include <stdexcept>
#include <system_error>
#include <utility>
#include <vector>

namespace fs = std::filesystem;

namespace fate {
namespace {
using Bytes = std::span<const unsigned char>;
using Huella = std::array<unsigned char, 32>;
using AvanceBytes = std::function<void(std::uint64_t)>;
constexpr std::size_t bloque = 1024 * 1024;

[[noreturn]] void errorWindows(const char* operacion) {
    throw std::system_error(static_cast<int>(GetLastError()), std::system_category(), operacion);
}

class Handle {
public:
    explicit Handle(HANDLE valor) : valor_(valor) {
        if (!valor_ || valor_ == INVALID_HANDLE_VALUE) errorWindows("No se pudo abrir un recurso");
    }
    ~Handle() { CloseHandle(valor_); }
    Handle(const Handle&) = delete;
    Handle& operator=(const Handle&) = delete;
    HANDLE valor() const { return valor_; }
private:
    HANDLE valor_;
};

Handle abrirLectura(const fs::path& ruta) {
    return Handle(CreateFileW(ruta.c_str(), GENERIC_READ, FILE_SHARE_READ, nullptr, OPEN_EXISTING,
                              FILE_FLAG_SEQUENTIAL_SCAN, nullptr));
}

class Sha256 {
public:
    Sha256() {
        if (BCryptOpenAlgorithmProvider(&algoritmo_, BCRYPT_SHA256_ALGORITHM, nullptr, 0) < 0) {
            throw std::runtime_error("No se pudo iniciar SHA-256.");
        }
        if (BCryptCreateHash(algoritmo_, &hash_, nullptr, 0, nullptr, 0, 0) < 0) {
            BCryptCloseAlgorithmProvider(algoritmo_, 0);
            throw std::runtime_error("No se pudo crear la comprobación SHA-256.");
        }
    }
    ~Sha256() {
        BCryptDestroyHash(hash_);
        BCryptCloseAlgorithmProvider(algoritmo_, 0);
    }
    Sha256(const Sha256&) = delete;
    Sha256& operator=(const Sha256&) = delete;

    void agregar(Bytes bytes) {
        if (BCryptHashData(hash_, const_cast<unsigned char*>(bytes.data()), static_cast<ULONG>(bytes.size()), 0) < 0) {
            throw std::runtime_error("Falló la comprobación SHA-256.");
        }
    }
    Huella obtener() {
        Huella resultado{};
        if (BCryptFinishHash(hash_, resultado.data(), static_cast<ULONG>(resultado.size()), 0) < 0) {
            throw std::runtime_error("No se pudo terminar la comprobación SHA-256.");
        }
        return resultado;
    }
private:
    BCRYPT_ALG_HANDLE algoritmo_{};
    BCRYPT_HASH_HANDLE hash_{};
};

struct Identidad {
    std::uint64_t tamano = 0;
    Huella huella{};
    bool operator==(const Identidad&) const = default;
};

const Identidad* versionPublicadaAnterior(const fs::path& ruta, std::uint64_t tamano) {
    // Identidades de los dos archivos que cambian en la actualización.
    static constexpr Identidad principal{293170776, {
        0xfb, 0x44, 0xc6, 0x3a, 0x1f, 0x9b, 0xb6, 0x14,
        0x86, 0x6a, 0x68, 0x3d, 0xba, 0xcd, 0x21, 0x9a,
        0x56, 0xf7, 0x1a, 0x0e, 0x4b, 0x9c, 0xcf, 0xb3,
        0x39, 0x44, 0x44, 0x7c, 0xaf, 0x12, 0x2d, 0x70}};
    static constexpr Identidad hanafuda{965230849, {
        0xb3, 0xd2, 0x26, 0x04, 0xd3, 0x05, 0x34, 0x3e,
        0xcf, 0xb5, 0x0e, 0xba, 0x43, 0x77, 0x0e, 0x97,
        0x7b, 0x37, 0xe9, 0xdf, 0xeb, 0x06, 0x5d, 0xf7,
        0xc1, 0x57, 0x3c, 0x00, 0xc3, 0x4d, 0xc0, 0xfe}};
    static constexpr Identidad principalConSelector{293166250, {
        0x50, 0x8b, 0xd1, 0x0c, 0xd0, 0xee, 0x4a, 0xc7,
        0x3e, 0xfe, 0xdb, 0x38, 0x85, 0x60, 0x1c, 0x8e,
        0x16, 0x21, 0x75, 0x14, 0xa9, 0xea, 0x62, 0xf4,
        0x4e, 0x11, 0x79, 0x71, 0x8d, 0x1f, 0x29, 0xeb}};
    if (ruta == L"obb/pack00m.bin") {
        if (tamano == principalConSelector.tamano) return &principalConSelector;
        return &principal;
    }
    if (ruta == L"obb/mge01.bin") return &hanafuda;
    return nullptr;
}

void posicionar(const Handle& archivo, std::uint64_t desplazamiento) {
    if (desplazamiento > static_cast<std::uint64_t>((std::numeric_limits<LONGLONG>::max)())) {
        throw std::runtime_error("El desplazamiento está fuera del archivo.");
    }
    LARGE_INTEGER distancia{};
    distancia.QuadPart = static_cast<LONGLONG>(desplazamiento);
    if (!SetFilePointerEx(archivo.valor(), distancia, nullptr, FILE_BEGIN)) errorWindows("No se pudo buscar un rango");
}

DWORD leer(const Handle& archivo, std::span<unsigned char> salida) {
    DWORD cantidad = 0;
    if (!ReadFile(archivo.valor(), salida.data(), static_cast<DWORD>(salida.size()), &cantidad, nullptr)) {
        errorWindows("No se pudo leer el archivo");
    }
    return cantidad;
}

void escribir(const Handle& archivo, Bytes datos) {
    while (!datos.empty()) {
        DWORD cantidad = 0;
        const auto longitud = static_cast<DWORD>(std::min(datos.size(), bloque));
        if (!WriteFile(archivo.valor(), datos.data(), longitud, &cantidad, nullptr)) errorWindows("No se pudo escribir el archivo");
        if (!cantidad) throw std::runtime_error("No se pudo completar la escritura.");
        datos = datos.subspan(cantidad);
    }
}

Identidad identificar(const Handle& archivo, const Handle* copia = nullptr, const AvanceBytes& avance = {}) {
    posicionar(archivo, 0);
    std::vector<unsigned char> buffer(bloque);
    Sha256 verificador;
    Identidad identidad;
    while (const auto cantidad = leer(archivo, buffer)) {
        const Bytes bytes(buffer.data(), cantidad);
        identidad.tamano += cantidad;
        verificador.agregar(bytes);
        if (copia) escribir(*copia, bytes);
        if (avance) avance(identidad.tamano);
    }
    identidad.huella = verificador.obtener();
    return identidad;
}

class Lector {
public:
    explicit Lector(Bytes bytes) : bytes_(bytes) {}
    bool vacio() const { return bytes_.empty(); }
    Bytes tomar(std::size_t cantidad) {
        if (cantidad > bytes_.size()) throw std::runtime_error("El parche está incompleto.");
        const auto parte = bytes_.first(cantidad);
        bytes_ = bytes_.subspan(cantidad);
        return parte;
    }
    std::uint64_t entero() {
        std::uint64_t valor = 0;
        const auto datos = tomar(8);
        for (std::size_t indice = 0; indice < datos.size(); ++indice) {
            valor |= static_cast<std::uint64_t>(datos[indice]) << (8 * indice);
        }
        return valor;
    }
private:
    Bytes bytes_;
};

struct Diferencia {
    Identidad original;
    Identidad nueva;
    Lector operaciones;
};

Diferencia leerDiferencia(Bytes diferencia) {
    Lector lector(diferencia);
    if (std::memcmp(lector.tomar(8).data(), "FHAPAT01", 8) != 0) {
        throw std::runtime_error("El formato del parche no es compatible.");
    }
    Identidad original{lector.entero()}, nueva{lector.entero()};
    std::ranges::copy(lector.tomar(original.huella.size()), original.huella.begin());
    std::ranges::copy(lector.tomar(nueva.huella.size()), nueva.huella.begin());
    if (!original.tamano || !nueva.tamano || lector.vacio()) throw std::runtime_error("El parche no contiene datos válidos.");
    return {original, nueva, lector};
}

void reconstruir(const Handle& original, const Handle& destino, Diferencia diferencia, const AvanceBytes& avance) {
    auto& lector = diferencia.operaciones;
    std::vector<unsigned char> buffer(bloque);
    std::uint64_t longitud = 0;
    Sha256 verificador;
    while (!lector.vacio()) {
        const unsigned tipo = lector.tomar(1).front();
        const auto inicio = lector.entero();
        auto cantidad = lector.entero();
        if (!cantidad || cantidad > diferencia.nueva.tamano - longitud || tipo > 1 ||
            (tipo == 0 && (inicio > diferencia.original.tamano || cantidad > diferencia.original.tamano - inicio)) ||
            (tipo == 1 && inicio != 0)) {
            throw std::runtime_error("El parche contiene un rango inválido.");
        }
        if (tipo == 0) posicionar(original, inicio);
        while (cantidad) {
            const auto paso = static_cast<std::size_t>(std::min<std::uint64_t>(cantidad, bloque));
            Bytes datos;
            if (tipo == 0) {
                if (leer(original, std::span(buffer).first(paso)) != paso) throw std::runtime_error("El original terminó durante la copia.");
                datos = Bytes(buffer.data(), paso);
            } else {
                datos = lector.tomar(paso);
            }
            escribir(destino, datos);
            verificador.agregar(datos);
            cantidad -= paso;
            longitud += paso;
            if (avance) avance(longitud);
        }
    }
    if (longitud != diferencia.nueva.tamano || verificador.obtener() != diferencia.nueva.huella) {
        throw std::runtime_error("El archivo reconstruido no coincide con la huella del parche.");
    }
}

bool existe(const fs::path& ruta) {
    const auto atributos = GetFileAttributesW(ruta.c_str());
    if (atributos != INVALID_FILE_ATTRIBUTES) {
        if (atributos & (FILE_ATTRIBUTE_REPARSE_POINT | FILE_ATTRIBUTE_DIRECTORY)) {
            throw std::runtime_error("La ruta de destino debe ser un archivo físico.");
        }
        return true;
    }
    const auto error = GetLastError();
    if (error != ERROR_FILE_NOT_FOUND && error != ERROR_PATH_NOT_FOUND) errorWindows("No se pudo verificar la ruta");
    return false;
}

class Temporal {
public:
    explicit Temporal(const fs::path& destino) {
        static std::atomic_uint64_t secuencia{0};
        for (unsigned intento = 0; intento < 32; ++intento) {
            ruta_ = destino;
            ruta_ += L".fate-es." + std::to_wstring(GetCurrentProcessId()) + L"." + std::to_wstring(++secuencia) + L".tmp";
            const auto creado = CreateFileW(ruta_.c_str(), GENERIC_WRITE, 0, nullptr, CREATE_NEW, FILE_ATTRIBUTE_NORMAL, nullptr);
            if (creado != INVALID_HANDLE_VALUE) {
                CloseHandle(creado);
                return;
            }
            if (GetLastError() != ERROR_FILE_EXISTS) errorWindows("No se pudo crear un archivo temporal");
        }
        throw std::runtime_error("No se pudo reservar un nombre temporal.");
    }
    Temporal(Temporal&& otro) noexcept : ruta_(std::move(otro.ruta_)) { otro.ruta_.clear(); }
    Temporal& operator=(Temporal&&) = delete;
    ~Temporal() { if (!ruta_.empty()) DeleteFileW(ruta_.c_str()); }
    const fs::path& ruta() const { return ruta_; }
    Handle abrir() const {
        return Handle(CreateFileW(ruta_.c_str(), GENERIC_WRITE, 0, nullptr, TRUNCATE_EXISTING,
                                  FILE_FLAG_SEQUENTIAL_SCAN | FILE_FLAG_OPEN_REPARSE_POINT, nullptr));
    }
    void publicar(const fs::path& destino, bool sustituir) {
        const DWORD flags = MOVEFILE_WRITE_THROUGH | (sustituir ? MOVEFILE_REPLACE_EXISTING : 0u);
        if (!MoveFileExW(ruta_.c_str(), destino.c_str(), flags)) errorWindows("No se pudo colocar el archivo verificado");
        ruta_.clear();
    }
private:
    fs::path ruta_;
};

void sincronizar(const Handle& archivo) {
    if (!FlushFileBuffers(archivo.valor())) errorWindows("No se pudo guardar el archivo");
}

fs::path rutaInterna(const fs::path& raiz, const fs::path& relativa) {
    if (relativa.empty() || relativa.has_root_path()) throw std::runtime_error("Ruta de parche inválida.");
    fs::path ruta = raiz;
    for (auto parte = relativa.begin(); parte != relativa.end(); ++parte) {
        const auto componente = parte->native();
        if (componente.empty() || componente == L"." || componente == L".." ||
            componente.find_first_of(L":*?") != std::wstring::npos || componente.back() == L'.' || componente.back() == L' ') {
            throw std::runtime_error("Ruta de parche inválida.");
        }
        ruta /= *parte;
        if (std::next(parte) == relativa.end()) break;
        const auto atributos = GetFileAttributesW(ruta.c_str());
        if (atributos == INVALID_FILE_ATTRIBUTES || !(atributos & FILE_ATTRIBUTE_DIRECTORY) ||
            (atributos & FILE_ATTRIBUTE_REPARSE_POINT)) {
            throw std::runtime_error("Falta una carpeta física del juego.");
        }
    }
    return ruta;
}

struct Cambio {
    fs::path destino;
    fs::path respaldo;
    Identidad previa;
    Temporal nuevo;
    Temporal vuelta;
    std::optional<Temporal> copia;
};

void verificar(const fs::path& ruta, const Identidad& identidad, const char* mensaje, const AvanceBytes& avance = {}) {
    if (!existe(ruta) || identificar(abrirLectura(ruta), nullptr, avance) != identidad) throw std::runtime_error(mensaje);
}

void prepararCopia(const Handle& fuente, const Temporal& temporal, const Identidad& identidad, const AvanceBytes& avance) {
    const auto destino = temporal.abrir();
    if (identificar(fuente, &destino, avance) != identidad) throw std::runtime_error("La copia no coincide con el original.");
    sincronizar(destino);
}
}

bool carpetaDelJuego(const fs::path& carpeta) {
    std::error_code error;
    return !carpeta.empty() && fs::is_regular_file(carpeta / L"obb" / L"pack00m.bin", error);
}

bool parcheInstalado(const fs::path& juego, std::span<const Archivo> archivos) {
    if (archivos.empty() || !carpetaDelJuego(juego)) return false;

    // Se reconoce la edición actual y la versión publicada que se puede actualizar.
    for (const auto& archivo : archivos) {
        std::error_code error;
        const auto tamano = fs::file_size(juego / archivo.ruta, error);
        const auto anterior = versionPublicadaAnterior(archivo.ruta, tamano);
        if (error || (tamano != leerDiferencia(archivo.diferencia).nueva.tamano
                      && (!anterior || tamano != anterior->tamano))) return false;
    }
    for (const auto& archivo : archivos) {
        const auto actual = identificar(abrirLectura(juego / archivo.ruta));
        const auto anterior = versionPublicadaAnterior(archivo.ruta, actual.tamano);
        if (actual != leerDiferencia(archivo.diferencia).nueva && (!anterior || actual != *anterior)) return false;
    }
    return true;
}

std::size_t ejecutar(const fs::path& juego, std::span<const Archivo> archivos, Operacion operacion,
                     const Avance& informar) {
    if (!carpetaDelJuego(juego)) throw std::runtime_error("No se encontró obb/pack00m.bin en la carpeta del juego.");
    if (archivos.empty()) throw std::runtime_error("Este ejecutable todavía no contiene un parche.");
    const auto raiz = fs::canonical(juego);
    // Se conserva un bloqueo exclusivo del directorio de trabajo mientras se prepara y aplica el lote.
    const auto bloqueo = Handle(CreateFileW((raiz / L".fate-es.instalacion.lock").c_str(), GENERIC_READ | GENERIC_WRITE,
        0, nullptr, OPEN_ALWAYS, FILE_ATTRIBUTE_TEMPORARY | FILE_FLAG_DELETE_ON_CLOSE | FILE_FLAG_OPEN_REPARSE_POINT, nullptr));
    std::vector<fs::path> registrados;
    std::vector<Cambio> cambios;
    cambios.reserve(archivos.size());
    double total = 0;
    if (informar) {
        for (const auto& archivo : archivos) {
            const auto d = leerDiferencia(archivo.diferencia);
            total += static_cast<double>(std::max(d.original.tamano, d.nueva.tamano));
        }
    }
    double preparado = 0;
    for (const auto& archivo : archivos) {
        const auto destino = rutaInterna(raiz, archivo.ruta);
        if (std::ranges::any_of(registrados, [&destino](const fs::path& previo) { return _wcsicmp(destino.c_str(), previo.c_str()) == 0; })) {
            throw std::runtime_error("El parche contiene un destino duplicado.");
        }
        registrados.push_back(destino);
        if (!existe(destino)) throw std::runtime_error("Falta un archivo requerido del juego.");
        const auto diferencia = leerDiferencia(archivo.diferencia);
        const auto mayor = std::max(diferencia.original.tamano, diferencia.nueva.tamano);
        const auto peso = static_cast<double>(mayor);
        const auto tramo = [&](double inicio, double ancho, std::uint64_t bytes, const wchar_t* etapa) -> AvanceBytes {
            if (!informar) return {};
            const auto emitir = [&, inicio, ancho, bytes, etapa](std::uint64_t hechos) {
                const auto fraccion = std::min(1.0, static_cast<double>(hechos) / static_cast<double>(bytes));
                informar(static_cast<int>(82.0 * (preparado + peso * (inicio + ancho * fraccion)) / total), etapa);
            };
            emitir(0);
            return emitir;
        };
        auto respaldo = destino;
        respaldo += L".fate-es.backup";
        if (!existe(respaldo)) {
            auto respaldoAnterior = destino;
            respaldoAnterior += L".fate-es.original";
            if (existe(respaldoAnterior)) respaldo = std::move(respaldoAnterior);
        }
        const auto entrada = abrirLectura(destino);
        const auto actual = identificar(entrada, nullptr, tramo(0, .20, mayor, L"Verificando archivos del juego…"));
        const bool versionActual = actual == diferencia.nueva;
        const auto anterior = versionPublicadaAnterior(archivo.ruta, actual.tamano);
        const bool yaAplicado = versionActual || (anterior && actual == *anterior);
        if (!yaAplicado && actual != diferencia.original) {
            throw std::runtime_error("La diferencia binaria no es compatible con " + archivo.ruta.generic_string() + ".");
        }
        const bool hayRespaldo = existe(respaldo);
        if (hayRespaldo) verificar(respaldo, diferencia.original, "El respaldo no coincide con el archivo original.",
                                   tramo(.20, .15, diferencia.original.tamano, L"Comprobando el respaldo…"));
        if (yaAplicado && !hayRespaldo) throw std::runtime_error("El juego tiene el parche aplicado y falta su respaldo.");
        const bool aplicar = operacion != Operacion::restaurar;
        if ((aplicar ? versionActual : !yaAplicado) && operacion != Operacion::reinstalar) {
            preparado += peso;
            continue;
        }

        Temporal nuevo(destino), vuelta(destino);
        std::optional<Temporal> copia;
        prepararCopia(entrada, vuelta, actual, tramo(.35, .20, actual.tamano, L"Preparando la copia de seguridad…"));
        if (aplicar) {
            if (!hayRespaldo) {
                copia.emplace(respaldo);
                prepararCopia(entrada, *copia, diferencia.original,
                              tramo(.55, .15, diferencia.original.tamano, L"Copiando el archivo original…"));
            }
            const auto salida = nuevo.abrir();
            const auto avance = tramo(.70, .30, diferencia.nueva.tamano, L"Reconstruyendo el archivo traducido…");
            if (yaAplicado) {
                reconstruir(abrirLectura(respaldo), salida, diferencia, avance);
            } else {
                reconstruir(entrada, salida, diferencia, avance);
            }
            sincronizar(salida);
        } else {
            prepararCopia(abrirLectura(respaldo), nuevo, diferencia.original,
                          tramo(.55, .45, diferencia.original.tamano, L"Restaurando el archivo original…"));
        }
        cambios.push_back({destino, respaldo, actual, std::move(nuevo), std::move(vuelta), std::move(copia)});
        preparado += peso;
    }
    if (informar) informar(82, L"Guardando los respaldos…");
    for (auto& cambio : cambios) {
        if (cambio.copia) cambio.copia->publicar(cambio.respaldo, false);
    }
    std::size_t colocados = 0;
    double totalColocacion = 0, verificado = 0;
    for (const auto& cambio : cambios) totalColocacion += static_cast<double>(cambio.previa.tamano);
    try {
        for (auto& cambio : cambios) {
            AvanceBytes avance;
            if (informar) avance = [&](std::uint64_t hechos) {
                informar(84 + static_cast<int>(15.0 * (verificado + static_cast<double>(hechos)) / totalColocacion),
                         L"Verificando y colocando los archivos…");
            };
            verificar(cambio.destino, cambio.previa, "Un archivo del juego cambió durante la preparación.", avance);
            cambio.nuevo.publicar(cambio.destino, true);
            verificado += static_cast<double>(cambio.previa.tamano);
            ++colocados;
        }
    } catch (...) {
        bool falloVuelta = false;
        while (colocados) {
            auto& cambio = cambios[--colocados];
            try {
                cambio.vuelta.publicar(cambio.destino, true);
            } catch (...) {
                falloVuelta = true;
            }
        }
        if (falloVuelta) throw std::runtime_error("No se pudo revertir todo el lote. Ejecuta Restaurar con el juego cerrado.");
        throw;
    }
    return cambios.size();
}
}
