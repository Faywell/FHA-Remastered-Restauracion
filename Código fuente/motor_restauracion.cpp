#define NOMINMAX
#define WIN32_LEAN_AND_MEAN
#include "motor_restauracion.hpp"

#include <filesystem>
#include <fstream>
#include <iterator>
#include <memory>
#include <objbase.h>
#include <stdexcept>
#include <system_error>

namespace fs = std::filesystem;

namespace {
constexpr int recursoMotor = 110;

fs::path crearDirectorioTemporal() {
    GUID guid{};
    if (FAILED(CoCreateGuid(&guid))) throw std::runtime_error("No se pudo asignar un directorio temporal.");
    wchar_t nombre[39]{};
    if (!StringFromGUID2(guid, nombre, 39)) throw std::runtime_error("No se pudo identificar la operación.");
    const auto ruta = fs::temp_directory_path() / (std::wstring(L"FHA-") + nombre);
    if (!fs::create_directory(ruta)) throw std::runtime_error("No se pudo preparar el directorio de la operación.");
    return ruta;
}

struct Temporal {
    fs::path directorio = crearDirectorioTemporal();
    fs::path motor = directorio / L"motor.exe";
    fs::path respuesta = directorio / L"respuesta.txt";
    fs::path registro = directorio / L"registro.txt";
    fs::path progreso = directorio / L"progreso.txt";

    ~Temporal() {
        std::error_code error;
        fs::remove(respuesta, error);
        fs::remove(motor, error);
        fs::remove(registro, error);
        fs::remove(progreso, error);
        fs::remove(directorio, error);
    }
};

struct CerrarHandle {
    void operator()(HANDLE h) const { if (h) CloseHandle(h); }
};

std::wstring citar(const std::wstring& valor) {
    std::wstring citado = L"\"";
    std::size_t barras = 0;
    for (const wchar_t c : valor) {
        if (c == L'\\') {
            ++barras;
            continue;
        }
        if (c == L'"') citado.append(barras + 1, L'\\');
        citado.append(barras, L'\\');
        barras = 0;
        citado += c;
    }
    citado.append(barras * 2, L'\\');
    return citado + L'"';
}

void extraer(HINSTANCE modulo, const fs::path& destino) {
    const auto recurso = FindResourceW(modulo, MAKEINTRESOURCEW(recursoMotor), MAKEINTRESOURCEW(10));
    const auto memoria = recurso ? LoadResource(modulo, recurso) : nullptr;
    const auto datos = memoria ? static_cast<const char*>(LockResource(memoria)) : nullptr;
    const auto tamano = recurso ? SizeofResource(modulo, recurso) : 0;
    if (!datos || !tamano) throw std::runtime_error("El instalador no contiene su motor integrado.");
    std::ofstream archivo(destino, std::ios::binary);
    archivo.write(datos, tamano);
    archivo.close();
    if (!archivo) throw std::runtime_error("No se pudo preparar el motor integrado.");
}

void leerAvance(const fs::path& ruta, const fate::Avance& informar) {
    constexpr const wchar_t* fases[] = {
        L"Comprobando los archivos de los dos juegos…",
        L"Preparando los guiones y los gráficos…",
        L"Convirtiendo los gráficos de 2005…",
        L"Componiendo y comprobando los paquetes originales…",
        L"Integrando los textos en español…",
        L"Preparando las voces japonesas…",
        L"Guardando los paquetes de restauración…",
        L"Verificando y activando los archivos del modo…",
        L"Verificando y retirando los archivos de restauración…",
        L"Quitando los modos preparados…",
        L"Comprobando el estado final del parche…",
    };
    std::ifstream archivo(ruta);
    int porcentaje = 0, fase = 0, ultimo = -1, ultimaFase = 0;
    while (archivo >> porcentaje >> fase) {
        if (porcentaje >= ultimo && porcentaje < 100 && fase >= 0 && fase < static_cast<int>(std::size(fases))) {
            ultimo = porcentaje;
            ultimaFase = fase;
        }
    }
    if (ultimo >= 0) informar(ultimo, fases[ultimaFase]);
}
}

namespace fate {
RespuestaRestauracion ejecutarMotorRestauracion(HINSTANCE modulo, const std::vector<std::wstring>& argumentos,
                                                const Avance& informar) {
    Temporal temporal;
    extraer(modulo, temporal.motor);
    auto comando = citar(temporal.motor.wstring());
    for (const auto& argumento : argumentos) comando += L" " + citar(argumento);
    comando += L" --respuesta " + citar(temporal.respuesta.wstring());
    if (informar) comando += L" --progreso " + citar(temporal.progreso.wstring());

    SECURITY_ATTRIBUTES atributos{sizeof(atributos), nullptr, TRUE};
    const auto f = CreateFileW(temporal.registro.c_str(), GENERIC_WRITE, FILE_SHARE_READ, &atributos,
                               CREATE_NEW, FILE_ATTRIBUTE_NORMAL, nullptr);
    const auto nul = CreateFileW(L"NUL", GENERIC_READ, FILE_SHARE_READ | FILE_SHARE_WRITE, &atributos,
                                 OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, nullptr);
    const std::unique_ptr<void, CerrarHandle> registro(f != INVALID_HANDLE_VALUE ? f : nullptr),
        entrada(nul != INVALID_HANDLE_VALUE ? nul : nullptr);
    if (!registro || !entrada) throw std::runtime_error("No se pudo preparar el registro del motor.");

    STARTUPINFOW detalles{};
    detalles.cb = sizeof(detalles);
    detalles.dwFlags = STARTF_USESTDHANDLES;
    detalles.hStdInput = entrada.get();
    detalles.hStdOutput = registro.get();
    detalles.hStdError = registro.get();
    PROCESS_INFORMATION proceso{};
    if (!CreateProcessW(temporal.motor.c_str(), comando.data(), nullptr, nullptr, TRUE, CREATE_NO_WINDOW,
                        nullptr, temporal.directorio.c_str(), &detalles, &proceso)) {
        throw std::runtime_error("No se pudo iniciar el motor integrado.");
    }
    const std::unique_ptr<void, CerrarHandle> principal(proceso.hProcess), hilo(proceso.hThread);
    DWORD espera;
    do {
        espera = WaitForSingleObject(principal.get(), informar ? 180 : INFINITE);
        if (informar) leerAvance(temporal.progreso, informar);
    } while (espera == WAIT_TIMEOUT);
    if (espera != WAIT_OBJECT_0) {
        throw std::runtime_error("No se pudo esperar la respuesta del motor.");
    }
    DWORD codigo = 1;
    if (!GetExitCodeProcess(principal.get(), &codigo)) {
        throw std::runtime_error("No se pudo consultar el resultado de la operación.");
    }

    std::ifstream respuesta(temporal.respuesta, std::ios::binary);
    RespuestaRestauracion salida{codigo == 0, {}, {}};
    if (!std::getline(respuesta, salida.estado)) {
        std::ifstream diagnostico(temporal.registro, std::ios::binary);
        std::string mensaje = "El motor terminó sin responder.";
        char fragmento[4096]{};
        if (diagnostico.read(fragmento, sizeof(fragmento)).gcount() > 0) {
            mensaje += "\n";
            mensaje.append(fragmento, static_cast<std::size_t>(diagnostico.gcount()));
        }
        throw std::runtime_error(mensaje);
    }
    salida.detalle.assign(std::istreambuf_iterator<char>(respuesta), std::istreambuf_iterator<char>());
    return salida;
}
}
