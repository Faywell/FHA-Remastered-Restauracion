#define NOMINMAX
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <commctrl.h>
#include <shellapi.h>
#include <shobjidl.h>

#include "motor_instalador.hpp"
#ifdef FATE_MOTOR_RESTAURACION
#include "motor_restauracion.hpp"
#endif

#include <algorithm>
#include <array>
#include <cstdint>
#include <filesystem>
#include <fstream>
#include <memory>
#include <optional>
#include <stdexcept>
#include <string>
#include <string_view>
#include <thread>
#include <utility>
#include <vector>

namespace fs = std::filesystem;

namespace {
constexpr int elegir = 101, aplicar = 102, restaurar = 103, modoRestauracion = 104;
constexpr int elegirLegado = 105, abrirRepositorio = 106;
constexpr int barraAvance = 107, porcentajeAvance = 108, indicadorAvance = 109;
#if defined(FATE_VISTA_RESTAURACION) || defined(FATE_RESTAURACION_FINAL)
constexpr bool vistaRestauracion = true;
#else
constexpr bool vistaRestauracion = false;
#endif
constexpr int espacioNotaLegado = vistaRestauracion ? 58 : 0;
constexpr int espacioRutaRestauracion = 27;
constexpr int espacioModos = vistaRestauracion ? 140 + espacioNotaLegado + espacioRutaRestauracion : 0;
constexpr auto creditoRestauracion = L"Basado en el trabajo de:";
constexpr auto urlRestauracion = L"https://github.com/Take00C/FHA-Restoration";
constexpr UINT operacionLista = WM_APP + 1;
constexpr UINT avanceListo = WM_APP + 2;
constexpr UINT_PTR relojAvance = 1;
constexpr int espacioAvance = 32;
constexpr std::array<const wchar_t*, 4> cuadrosActividad{L"◴", L"◷", L"◶", L"◵"};
constexpr COLORREF fondo = RGB(24, 22, 34), panel = RGB(37, 33, 52), texto = RGB(250, 242, 247);
constexpr COLORREF secundario = RGB(201, 190, 215), rosa = RGB(231, 137, 175), oscuro = RGB(36, 22, 40);
constexpr DWORD estiloVentana = WS_OVERLAPPED | WS_CAPTION | WS_SYSMENU | WS_MINIMIZEBOX;

struct Resultado {
    bool correcto = false;
    std::wstring detalle;
    std::optional<bool> instalado;
#ifdef FATE_MOTOR_RESTAURACION
    std::optional<int> variante;
    std::optional<int> modosPreparados;
#endif
};

std::wstring textoWindows(const char* bytes) {
    const auto n = MultiByteToWideChar(CP_UTF8, 0, bytes, -1, nullptr, 0);
    if (n <= 1) return L"No se pudo completar la operación.";
    std::wstring resultado(static_cast<std::size_t>(n), L'\0');
    MultiByteToWideChar(CP_UTF8, 0, bytes, -1, resultado.data(), n);
    resultado.pop_back();
    return resultado;
}

std::vector<fate::Archivo> archivosIncluidos(HINSTANCE modulo) {
    std::vector<fate::Archivo> resultado;
    const struct { int recurso; const wchar_t* ruta; } opciones[] = {
        {101, L"obb/pack00m.bin"}, {102, L"smashboot.dat"}, {103, L"boot.dat"}, {104, L"obb/pack10d.bin"},
        {105, L"obb/pack00d.bin"}, {106, L"obb/mge00.bin"}, {107, L"obb/mge01.bin"}, {108, L"obb/pack11d.bin"}
    };
    for (const auto& opcion : opciones) {
        const HRSRC recurso = FindResourceW(modulo, MAKEINTRESOURCEW(opcion.recurso), MAKEINTRESOURCEW(10));
        if (!recurso) continue;
        const HGLOBAL memoria = LoadResource(modulo, recurso);
        const auto datos = static_cast<const unsigned char*>(memoria ? LockResource(memoria) : nullptr);
        const auto longitud = SizeofResource(modulo, recurso);
        if (!datos || !longitud) throw std::runtime_error("No se pudo leer el parche integrado.");
        resultado.push_back({opcion.ruta, {datos, longitud}});
    }
    return resultado;
}

fs::path carpetaDesdeMarcador(const fs::path& archivo) {
    const auto obb = archivo.parent_path();
    if (_wcsicmp(archivo.filename().c_str(), L"pack00m.bin") != 0 ||
        _wcsicmp(obb.filename().c_str(), L"obb") != 0) return {};
    return obb.parent_path();
}

fs::path elegirArchivo(HWND ventana, bool legado = false) {
    IFileOpenDialog* puntero = nullptr;
    if (FAILED(CoCreateInstance(__uuidof(FileOpenDialog), nullptr, CLSCTX_INPROC_SERVER, IID_PPV_ARGS(&puntero)))) return {};
    const auto liberar = [](IFileOpenDialog* objeto) { objeto->Release(); };
    std::unique_ptr<IFileOpenDialog, decltype(liberar)> selector(puntero, liberar);
    DWORD opciones = 0;
    selector->GetOptions(&opciones);
    selector->SetOptions(opciones | FOS_FILEMUSTEXIST | FOS_FORCEFILESYSTEM | FOS_PATHMUSTEXIST);
    const COMDLG_FILTERSPEC tipo{L"Paquete principal del juego", legado ? L"data.xp3" : L"pack00m.bin"};
    selector->SetFileTypes(1, &tipo);
    selector->SetTitle(legado ? L"Selecciona data.xp3 de Fate/hollow ataraxia (2005)"
        : L"Selecciona obb\\pack00m.bin de Fate/hollow ataraxia REMASTERED");
    if (FAILED(selector->Show(ventana))) return {};
    IShellItem* item = nullptr;
    if (FAILED(selector->GetResult(&item))) return {};
    PWSTR ruta = nullptr;
    const auto obtenido = item->GetDisplayName(SIGDN_FILESYSPATH, &ruta);
    item->Release();
    const fs::path salida = SUCCEEDED(obtenido) && ruta ? fs::path(ruta) : fs::path();
    CoTaskMemFree(ruta);
    return salida;
}

bool archivoLegadoValido(const fs::path& archivo) {
    if (_wcsicmp(archivo.filename().c_str(), L"data.xp3") != 0) return false;
    constexpr std::array<unsigned char, 11> firma{0x58, 0x50, 0x33, 0x0d, 0x0a, 0x20, 0x0a, 0x1a, 0x8b, 0x67, 0x01};
    std::array<unsigned char, firma.size()> leida{};
    std::ifstream entrada(archivo, std::ios::binary);
    if (!entrada.read(reinterpret_cast<char*>(leida.data()), leida.size()) || leida != firma) return false;
    std::array<unsigned char, 8> puntero{};
    if (!entrada.read(reinterpret_cast<char*>(puntero.data()), puntero.size())) return false;
    std::uint64_t posicion = 0;
    for (std::size_t i = 0; i < puntero.size(); ++i) posicion |= std::uint64_t(puntero[i]) << (8 * i);
    if (!entrada.seekg(0, std::ios::end)) return false;
    return posicion >= firma.size() + puntero.size() && posicion < static_cast<std::uint64_t>(entrada.tellg());
}

class Ventana {
public:
    explicit Ventana(HINSTANCE modulo) : modulo_(modulo), archivos_(archivosIncluidos(modulo)) {}
    ~Ventana() {
        if (trabajo_.joinable()) trabajo_.join();
        for (auto fuente : fuentes_) if (fuente) DeleteObject(fuente);
        DeleteObject(pincelFondo_);
        DeleteObject(pincelPanel_);
    }
    HWND crear(int mostrar) {
        WNDCLASSEXW clase{};
        clase.cbSize = sizeof(clase);
        clase.hInstance = modulo_;
        clase.lpszClassName = L"FateESInstalador";
        clase.lpfnWndProc = recibir;
        clase.hCursor = LoadCursorW(nullptr, MAKEINTRESOURCEW(32512));
        clase.hIcon = LoadIconW(modulo_, MAKEINTRESOURCEW(100));
        clase.hIconSm = clase.hIcon;
        clase.hbrBackground = pincelFondo_;
        if (!RegisterClassExW(&clase)) return nullptr;
        const auto dpi = GetDpiForSystem();
        RECT tamano{0, 0, MulDiv(650, dpi, 96), MulDiv(480 + espacioModos + espacioAvance, dpi, 96)};
        AdjustWindowRectExForDpi(&tamano, estiloVentana, FALSE, 0, dpi);
        const auto ancho = tamano.right - tamano.left, alto = tamano.bottom - tamano.top;
        const auto rotulo = vistaRestauracion ? L"Fate/hollow ataraxia · Parche sin censura" : L"Fate/hollow ataraxia · Traducción al español";
        const auto ventana = CreateWindowExW(0, clase.lpszClassName, rotulo,
            estiloVentana, (GetSystemMetrics(SM_CXSCREEN) - ancho) / 2, (GetSystemMetrics(SM_CYSCREEN) - alto) / 2,
            ancho, alto, nullptr, nullptr, modulo_, this);
        if (ventana) ShowWindow(ventana, mostrar);
        return ventana;
    }

private:
    enum Fuente { normal, titulo, subtitulo, insignia, enlace };
    HINSTANCE modulo_;
    HWND ventana_ = nullptr, campo_ = nullptr, status_ = nullptr, elegir_ = nullptr, aplicar_ = nullptr, restaurar_ = nullptr;
    HWND titulo_ = nullptr, version_ = nullptr, encabezado_ = nullptr, aviso_ = nullptr;
    HWND idioma_ = nullptr, creditos_ = nullptr, asistencia_ = nullptr;
    HWND etiquetaModo_ = nullptr, modo_ = nullptr;
    HWND encabezadoLegado_ = nullptr, campoLegado_ = nullptr, elegirLegado_ = nullptr;
    HWND notaLegado_ = nullptr, notaRuta_ = nullptr, basado_ = nullptr, repositorio_ = nullptr;
    HWND barra_ = nullptr, porcentaje_ = nullptr, indicador_ = nullptr;
    HFONT fuentes_[5]{};
    HBRUSH pincelFondo_ = CreateSolidBrush(fondo), pincelPanel_ = CreateSolidBrush(panel);
    UINT dpi_ = 96;
    fs::path carpeta_;
    fs::path legado_;
#ifdef FATE_MOTOR_RESTAURACION
    fs::path marcadorRestauracion_;
    int modosPreparados_ = 0;
    int varianteInstalada_ = 0;
#endif
    std::vector<fate::Archivo> archivos_;
    std::thread trabajo_;
    bool ocupado_ = false;
    bool instalado_ = false;
    bool mostrandoAvance_ = false;
    int porcentajeVisible_ = 0;
    int fotograma_ = 0;

    int escala(int px) const { return MulDiv(px, static_cast<int>(dpi_), 96); }

    HWND control(const wchar_t* clase, const wchar_t* contenido, DWORD estilo, int id = 0) {
        return CreateWindowExW(0, clase, contenido, WS_CHILD | WS_VISIBLE | estilo, 0, 0, 0, 0, ventana_,
            reinterpret_cast<HMENU>(static_cast<INT_PTR>(id)), modulo_, nullptr);
    }

    void prepararFuentes() {
        for (auto fuente : fuentes_) if (fuente) DeleteObject(fuente);
        fuentes_[normal] = CreateFontW(-escala(16), 0, 0, 0, FW_NORMAL, 0, 0, 0, DEFAULT_CHARSET, 0, 0, CLEARTYPE_QUALITY, 0, L"Segoe UI");
        fuentes_[titulo] = CreateFontW(-escala(32), 0, 0, 0, FW_SEMIBOLD, 0, 0, 0, DEFAULT_CHARSET, 0, 0, CLEARTYPE_QUALITY, 0, L"Segoe UI");
        fuentes_[subtitulo] = CreateFontW(-escala(19), 0, 0, 0, FW_SEMIBOLD, 0, 0, 0, DEFAULT_CHARSET, 0, 0, CLEARTYPE_QUALITY, 0, L"Segoe UI");
        fuentes_[insignia] = CreateFontW(-escala(11), 0, 0, 0, FW_SEMIBOLD, 0, 0, 0, DEFAULT_CHARSET, 0, 0, CLEARTYPE_QUALITY, 0, L"Segoe UI");
        for (const auto control : {campo_, status_, elegir_, aplicar_, restaurar_, aviso_, version_, idioma_, creditos_, porcentaje_}) {
            SendMessageW(control, WM_SETFONT, reinterpret_cast<WPARAM>(fuentes_[normal]), TRUE);
        }
        SendMessageW(titulo_, WM_SETFONT, reinterpret_cast<WPARAM>(fuentes_[titulo]), TRUE);
        SendMessageW(encabezado_, WM_SETFONT, reinterpret_cast<WPARAM>(fuentes_[subtitulo]), TRUE);
        SendMessageW(indicador_, WM_SETFONT, reinterpret_cast<WPARAM>(fuentes_[subtitulo]), TRUE);
        SendMessageW(asistencia_, WM_SETFONT, reinterpret_cast<WPARAM>(fuentes_[insignia]), TRUE);
        if constexpr (vistaRestauracion) {
            fuentes_[enlace] = CreateFontW(-escala(16), 0, 0, 0, FW_NORMAL, 0, TRUE, 0, DEFAULT_CHARSET, 0, 0, CLEARTYPE_QUALITY, 0, L"Segoe UI");
            for (const auto control : {campoLegado_, elegirLegado_, etiquetaModo_, notaLegado_, notaRuta_, basado_}) {
                SendMessageW(control, WM_SETFONT, reinterpret_cast<WPARAM>(fuentes_[normal]), TRUE);
            }
            SendMessageW(encabezadoLegado_, WM_SETFONT, reinterpret_cast<WPARAM>(fuentes_[subtitulo]), TRUE);
            SendMessageW(modo_, WM_SETFONT, reinterpret_cast<WPARAM>(fuentes_[normal]), TRUE);
            SendMessageW(repositorio_, WM_SETFONT, reinterpret_cast<WPARAM>(fuentes_[enlace]), TRUE);
        }
    }

    void colocar() {
        const auto mover = [this](HWND control, int x, int y, int ancho, int alto) {
            MoveWindow(control, escala(x), escala(y), escala(ancho), escala(alto), TRUE);
        };
        mover(titulo_, 34, 27, 578, 44);
        mover(version_, 36, 77, 575, 27);
        mover(idioma_, 36, 132, 575, 27);
        const int espacioLegado = vistaRestauracion ? 78 + espacioNotaLegado : 0;
        mover(encabezado_, 36, 174 + espacioLegado, 575, 27);
        mover(campo_, 38, 210 + espacioLegado, 460, 34);
        mover(elegir_, 510, 204 + espacioLegado, 102, 40);
        if constexpr (vistaRestauracion) {
            mover(encabezadoLegado_, 36, 174, 575, 27);
            mover(campoLegado_, 38, 210, 460, 34);
            mover(elegirLegado_, 510, 204, 102, 40);
            mover(notaLegado_, 36, 250, 575, 43);
            mover(notaRuta_, 36, 250 + espacioLegado, 575, 23);
            mover(etiquetaModo_, 36, 344 + espacioNotaLegado + espacioRutaRestauracion, 108, 26);
            mover(modo_, 156, 341 + espacioNotaLegado + espacioRutaRestauracion, 268, 120);
            const auto dc = GetDC(ventana_);
            const auto fuenteAnterior = SelectObject(dc, fuentes_[normal]);
            RECT medida{};
            DrawTextW(dc, creditoRestauracion, -1, &medida, DT_CALCRECT | DT_SINGLELINE | DT_NOPREFIX);
            SelectObject(dc, fuenteAnterior);
            ReleaseDC(ventana_, dc);

            const int inicioCredito = escala(176);
            const int anchoCredito = medida.right + escala(6);
            MoveWindow(basado_, inicioCredito, escala(439 + espacioModos + espacioAvance),
                       anchoCredito, escala(23), TRUE);
            MoveWindow(repositorio_, inicioCredito + anchoCredito, escala(436 + espacioModos + espacioAvance),
                       escala(82), escala(23), TRUE);
        }
        mover(aplicar_, 36, 264 + espacioModos, 222, 44);
        mover(restaurar_, 270, 264 + espacioModos, 184, 44);
        mover(aviso_, 36, 320 + espacioModos, 575, 42);
        mover(status_, 36, 373 + espacioModos, 575, 44);
        mover(indicador_, 35, 418 + espacioModos, 25, 25);
        mover(barra_, 70, 425 + espacioModos, 468, 12);
        mover(porcentaje_, 550, 421 + espacioModos, 62, 23);
        mover(creditos_, 36, 439 + espacioModos + espacioAvance, 92, 23);
        mover(asistencia_, 132, 439 + espacioModos + espacioAvance, 26, 18);
    }

    void actualizarAvance(int valor, const wchar_t* fase = nullptr) {
        if (valor != porcentajeVisible_) {
            porcentajeVisible_ = valor;
            SendMessageW(barra_, PBM_SETPOS, static_cast<WPARAM>(valor), 0);
            SetWindowTextW(porcentaje_, (std::to_wstring(valor) + L" %").c_str());
        }
        if (fase) SetWindowTextW(status_, fase);
    }

    void iniciarAvance() {
        mostrandoAvance_ = true;
        actualizarAvance(0);
        fotograma_ = 0;
        SetWindowTextW(indicador_, cuadrosActividad[0]);
        for (auto control : {barra_, porcentaje_, indicador_}) ShowWindow(control, SW_SHOW);
        SetTimer(ventana_, relojAvance, 135, nullptr);
    }

    fate::Avance informarAvance() {
        return [this, anterior = -1, faseAnterior = static_cast<const wchar_t*>(nullptr)]
            (int valor, const wchar_t* fase) mutable {
                valor = std::clamp(valor, std::max(0, anterior), 99);
                if (valor == anterior && fase == faseAnterior) return;
                PostMessageW(ventana_, avanceListo, static_cast<WPARAM>(valor), reinterpret_cast<LPARAM>(fase));
                anterior = valor;
                faseAnterior = fase;
            };
    }

#ifdef FATE_PREPARADOR_RESTAURACION
    bool preparado(LRESULT variante) const {
        return variante >= 1 && variante <= 2 && (modosPreparados_ & (1 << (variante - 1))) != 0;
    }
#endif

    void disponibilidad() {
        [[maybe_unused]] const bool lista = !vistaRestauracion && !ocupado_ && !carpeta_.empty() && !archivos_.empty();
        if constexpr (!vistaRestauracion) SetWindowTextW(aplicar_, instalado_ ? L"Reinstalar traducción" : L"Aplicar traducción");
#ifdef FATE_PREPARADOR_RESTAURACION
        const auto seleccion = SendMessageW(modo_, CB_GETCURSEL, 0, 0);
        const bool conocido = preparado(seleccion);
        const bool sePuedeCambiar = seleccion > 0 &&
            (conocido || !legado_.empty() || varianteInstalada_ != 0);
        SetWindowTextW(aplicar_, seleccion <= 0 ? L"Instalar restauración"
            : seleccion == varianteInstalada_ ? L"Reparar restauración"
            : varianteInstalada_ != 0 ? L"Cambiar modo"
            : L"Instalar restauración");
        EnableWindow(aplicar_, !ocupado_ && !marcadorRestauracion_.empty() && sePuedeCambiar);
#else
        EnableWindow(aplicar_, lista);
#endif
#ifdef FATE_MOTOR_RESTAURACION
        EnableWindow(restaurar_, !ocupado_ && (instalado_ || modosPreparados_ != 0) && !marcadorRestauracion_.empty());
#else
        EnableWindow(restaurar_, lista);
#endif
        EnableWindow(elegir_, !ocupado_);
        if constexpr (vistaRestauracion) {
            EnableWindow(elegirLegado_, !ocupado_);
            EnableWindow(modo_, !ocupado_);
        }
    }

#ifdef FATE_MOTOR_RESTAURACION
    enum class TrabajoRestauracion { consultar, activar, retirar };

    void operarRestauracion(TrabajoRestauracion operacion) {
        if (ocupado_ || marcadorRestauracion_.empty()) return;
        const bool quitar = operacion == TrabajoRestauracion::retirar;
        std::vector<std::wstring> argumentos{
            quitar ? L"quitar" : L"estado", marcadorRestauracion_.wstring()
        };
        const auto estado = quitar ? L"Retirando los paquetes de restauración…" : L"Comprobando el estado de la restauración…";
        const wchar_t* mensaje = estado;
        bool reinstalar = false;
        bool reparar = false;
#ifdef FATE_PREPARADOR_RESTAURACION
        if (operacion == TrabajoRestauracion::activar) {
            const auto variante = SendMessageW(modo_, CB_GETCURSEL, 0, 0);
            if (variante < 1 || variante > 2) return;
            const bool conocido = preparado(variante);
            reinstalar = varianteInstalada_ != 0;
            reparar = variante == varianteInstalada_;
            if (!conocido && legado_.empty() && !reinstalar) return;
            argumentos.front() = L"aplicar";
            argumentos.insert(argumentos.end(), {L"--modo", variante == 1 ? L"original" : L"sin_mosaicos"});
            if (reparar) {
                const auto decision = MessageBoxW(ventana_,
                    L"Se volverán a escribir los dos archivos de la restauración. "
                    L"Los archivos originales del Remastered y sus respaldos se conservarán.",
                    L"Reparar restauración", MB_OKCANCEL | MB_ICONQUESTION | MB_DEFBUTTON2);
                if (decision != IDOK) return;
            }
            if (reinstalar) argumentos.emplace_back(L"--reinstalar");
            if ((!conocido || reinstalar) && !legado_.empty()) {
                argumentos.insert(argumentos.end(), {L"--datos-2005", legado_.wstring()});
            }
            mensaje = reparar ? L"Reparando la restauración…"
                : reinstalar ? L"Instalando el modo seleccionado…"
                : L"Instalando la restauración…";
        }
#endif
        argumentos.emplace_back(L"--listar-modos");
        const bool medir = operacion != TrabajoRestauracion::consultar;
        ocupado_ = true;
        disponibilidad();
        SetWindowTextW(status_, mensaje);
        if (medir) iniciarAvance();
        trabajo_ = std::thread([this, argumentos = std::move(argumentos), quitar, medir, reinstalar, reparar] {
            auto resultado = std::make_unique<Resultado>();
            try {
                const auto respuesta = fate::ejecutarMotorRestauracion(modulo_, argumentos,
                                                                      medir ? informarAvance() : fate::Avance{});
                resultado->correcto = respuesta.correcta;
                if (respuesta.correcta && respuesta.detalle.size() == 7
                    && respuesta.detalle.starts_with("modos=")
                    && respuesta.detalle[6] >= '0' && respuesta.detalle[6] <= '3') {
                    resultado->modosPreparados = respuesta.detalle[6] - '0';
                }
                if (!respuesta.correcta) {
                    resultado->detalle = textoWindows(respuesta.detalle.c_str());
                } else if (respuesta.estado == "original" || respuesta.estado == "sin_mosaicos"
                           || respuesta.estado == "original-reparar" || respuesta.estado == "sin_mosaicos-reparar") {
                    const bool originales = respuesta.estado.starts_with("original");
                    resultado->variante = originales ? 1 : 2;
                    resultado->instalado = true;
                    if (respuesta.estado.ends_with("-reparar")) {
                        resultado->detalle = L"Faltan archivos de la restauración o han cambiado. Puedes repararla.";
                    } else if (reinstalar) {
                        resultado->detalle = reparar ? L"Se reparó la restauración." : L"Se instaló el modo seleccionado.";
                    } else {
                        resultado->detalle = originales ? L"Restauración activa con gráficos originales de 2005."
                            : L"Restauración activa con gráficos sin mosaicos.";
                    }
                } else if (respuesta.estado == "desactivada") {
                    resultado->variante = 0;
                    resultado->instalado = false;
                    resultado->detalle = quitar ? L"Se retiró la restauración." : L"Restauración desactivada.";
                    if (!quitar && resultado->modosPreparados.value_or(0) != 0) {
                        resultado->detalle += L" Puedes volver a activar un modo preparado.";
                    }
                } else {
                    resultado->instalado = true;
                    resultado->detalle = L"Hay una operación pendiente de recuperar.";
                }
            } catch (const std::exception& error) {
                resultado->correcto = false;
                resultado->detalle = textoWindows(error.what());
            }
            if (PostMessageW(ventana_, operacionLista, 0, reinterpret_cast<LPARAM>(resultado.get()))) resultado.release();
        });
    }
#endif

    void seleccionarLegado(const fs::path& archivo) {
        const bool valido = archivoLegadoValido(archivo);
        legado_ = valido ? archivo : fs::path{};
        SetWindowTextW(campoLegado_, archivo.c_str());
        SetWindowTextW(status_, valido ? (carpeta_.empty()
            ? L"Archivo de 2005 detectado. Selecciona obb\\pack00m.bin del Remastered."
            : L"Archivo de 2005 detectado. Puedes elegir un modo de restauración.")
            : L"Selecciona un archivo data.xp3 válido del juego de 2005.");
        disponibilidad();
    }

    void seleccionar(const fs::path& seleccion) {
        instalado_ = false;
        for (auto control : {barra_, porcentaje_, indicador_}) ShowWindow(control, SW_HIDE);
        const auto raiz = carpetaDesdeMarcador(seleccion);
        const bool valida = fate::carpetaDelJuego(raiz);
        carpeta_ = valida ? raiz : fs::path{};
#ifdef FATE_MOTOR_RESTAURACION
        marcadorRestauracion_ = valida ? seleccion : fs::path{};
        modosPreparados_ = 0;
        varianteInstalada_ = 0;
#endif
        SetWindowTextW(campo_, seleccion.c_str());
        if (!valida) {
            constexpr auto aviso = L"Selecciona el archivo pack00m.bin dentro de la carpeta obb del juego.";
            SetWindowTextW(status_, aviso);
            disponibilidad();
            MessageBoxW(ventana_, aviso, L"Archivo incorrecto", MB_OK | MB_ICONWARNING);
            return;
        }
        if constexpr (vistaRestauracion) {
#ifdef FATE_MOTOR_RESTAURACION
            operarRestauracion(TrabajoRestauracion::consultar);
#else
            SetWindowTextW(status_, L"Archivo del juego detectado. Esta vista previa no instala el parche.");
            disponibilidad();
#endif
            return;
        }
        if (archivos_.empty()) {
            SetWindowTextW(status_, L"El instalador no contiene un parche integrado.");
            disponibilidad();
            return;
        }
        ocupado_ = true;
        disponibilidad();
        SetWindowTextW(status_, L"Carpeta del juego detectada. Comprobando si el parche está instalado…");
        trabajo_ = std::thread([this, raiz] {
            auto resultado = std::make_unique<Resultado>();
            try {
                resultado->instalado = fate::parcheInstalado(raiz, archivos_);
                resultado->correcto = true;
                resultado->detalle = *resultado->instalado
                    ? L"La traducción está instalada. Puedes reinstalarla o restaurar el original."
                    : L"Carpeta del juego detectada. Puedes aplicar la traducción.";
            } catch (const std::exception& error) {
                resultado->detalle = textoWindows(error.what());
            }
            if (PostMessageW(ventana_, operacionLista, 0, reinterpret_cast<LPARAM>(resultado.get()))) resultado.release();
        });
    }

    void operar(fate::Operacion modo) {
        if constexpr (vistaRestauracion) {
#ifdef FATE_MOTOR_RESTAURACION
            if (modo == fate::Operacion::restaurar) operarRestauracion(TrabajoRestauracion::retirar);
#ifdef FATE_PREPARADOR_RESTAURACION
            else operarRestauracion(TrabajoRestauracion::activar);
#endif
#endif
            return;
        }
        if (ocupado_ || carpeta_.empty() || archivos_.empty()) return;
        if (!fate::carpetaDelJuego(carpeta_)) {
            seleccionar(carpeta_ / L"obb" / L"pack00m.bin");
            return;
        }
        ocupado_ = true;
        disponibilidad();
        SetWindowTextW(status_, L"Comprobando archivos. Espera a que termine la operación…");
        iniciarAvance();
        const auto carpeta = carpeta_;
        trabajo_ = std::thread([this, carpeta, modo] {
            auto resultado = std::make_unique<Resultado>();
            try {
                const auto editados = fate::ejecutar(carpeta, archivos_, modo, informarAvance());
                resultado->correcto = true;
                resultado->instalado = modo != fate::Operacion::restaurar;
                if (modo == fate::Operacion::reinstalar) {
                    resultado->detalle = L"Traducción reinstalada. Se conservaron los respaldos originales.";
                } else if (*resultado->instalado) {
                    resultado->detalle = editados
                        ? L"Traducción aplicada. Se guardaron los respaldos originales."
                        : L"La traducción ya estaba aplicada.";
                } else {
                    resultado->detalle = editados
                        ? L"Se restauraron los archivos originales." : L"Los archivos originales ya estaban activos.";
                }
            } catch (const std::exception& error) {
                resultado->detalle = textoWindows(error.what());
            }
            if (PostMessageW(ventana_, operacionLista, 0, reinterpret_cast<LPARAM>(resultado.get()))) resultado.release();
        });
    }

    LRESULT dibujarBoton(const DRAWITEMSTRUCT& datos) {
        if (datos.CtlID == abrirRepositorio) {
            RECT r = datos.rcItem;
            FillRect(datos.hDC, &r, pincelFondo_);
            const auto anterior = SelectObject(datos.hDC, fuentes_[enlace]);
            SetBkMode(datos.hDC, TRANSPARENT);
            SetTextColor(datos.hDC, rosa);
            DrawTextW(datos.hDC, L"Take00C", -1, &r, DT_LEFT | DT_SINGLELINE | DT_VCENTER);
            SelectObject(datos.hDC, anterior);
            if (datos.itemState & ODS_FOCUS) DrawFocusRect(datos.hDC, &r);
            return TRUE;
        }
        const bool principal = datos.CtlID == aplicar;
        const bool deshabilitado = (datos.itemState & ODS_DISABLED) != 0;
        const COLORREF base = deshabilitado ? panel : (principal ? rosa : RGB(60, 51, 77));
        const COLORREF colorTexto = deshabilitado ? secundario : (principal ? oscuro : texto);
        const HBRUSH pincel = CreateSolidBrush(base);
        const HGDIOBJ viejo = SelectObject(datos.hDC, pincel);
        const auto lapiz = SelectObject(datos.hDC, GetStockObject(NULL_PEN));
        const RECT r = datos.rcItem;
        FillRect(datos.hDC, &r, pincelFondo_);
        RoundRect(datos.hDC, r.left, r.top, r.right, r.bottom, escala(11), escala(11));
        SelectObject(datos.hDC, lapiz);
        SelectObject(datos.hDC, viejo);
        DeleteObject(pincel);
        wchar_t rotulo[96]{};
        GetWindowTextW(datos.hwndItem, rotulo, static_cast<int>(std::size(rotulo)));
        SetBkMode(datos.hDC, TRANSPARENT);
        SetTextColor(datos.hDC, colorTexto);
        const auto fuenteAnterior = SelectObject(datos.hDC, fuentes_[normal]);
        RECT interior = r;
        if (datos.itemState & ODS_SELECTED) OffsetRect(&interior, 0, escala(1));
        DrawTextW(datos.hDC, rotulo, -1, &interior, DT_CENTER | DT_SINGLELINE | DT_VCENTER);
        SelectObject(datos.hDC, fuenteAnterior);
        if (datos.itemState & ODS_FOCUS) {
            InflateRect(&interior, -escala(4), -escala(4));
            DrawFocusRect(datos.hDC, &interior);
        }
        return TRUE;
    }

    LRESULT mensaje(UINT id, WPARAM w, LPARAM l) {
        switch (id) {
        case WM_CREATE:
            dpi_ = GetDpiForWindow(ventana_);
            titulo_ = control(L"STATIC", L"Fate/hollow ataraxia", SS_NOPREFIX);
#if defined(FATE_VISTA_RESTAURACION) || defined(FATE_RESTAURACION_FINAL)
            version_ = control(L"STATIC", L"REMASTERED  ·  Restauración de contenido de 2005", SS_NOPREFIX);
            idioma_ = control(L"STATIC", L"El español de las escenas restauradas usa la ranura de chino simplificado.", SS_NOPREFIX);
#elif defined(FATE_PILOTO)
            version_ = control(L"STATIC", L"REMASTERED  ·  Prueba localizada de interfaz", SS_NOPREFIX);
#else
            version_ = control(L"STATIC", L"REMASTERED  ·  Traducción integral al español", SS_NOPREFIX);
            idioma_ = control(L"STATIC", L"El español sustituye al chino simplificado en el selector del juego.", SS_NOPREFIX);
#endif
            if constexpr (vistaRestauracion) {
                encabezadoLegado_ = control(L"STATIC", L"Fate/hollow ataraxia (2005)", SS_NOPREFIX);
                campoLegado_ = control(L"EDIT", L"", ES_READONLY | ES_AUTOHSCROLL | WS_TABSTOP);
                SendMessageW(campoLegado_, EM_SETCUEBANNER, FALSE, reinterpret_cast<LPARAM>(L"Selecciona data.xp3"));
                elegirLegado_ = control(L"BUTTON", L"Examinar…", BS_OWNERDRAW | WS_TABSTOP, elegirLegado);
                notaLegado_ = control(L"STATIC", L"Puedes buscarlo en sukebei.nyaa.si con el nombre\r\n"
                    L"\"Fate/Hollow Ataraxia [English Patched, Voice Patch Final v1.0.0]\"", SS_NOPREFIX);
            }
            encabezado_ = control(L"STATIC", vistaRestauracion ? L"Fate/hollow ataraxia REMASTERED" : L"Archivo del juego", SS_NOPREFIX);
            campo_ = control(L"EDIT", L"", ES_READONLY | ES_AUTOHSCROLL | WS_TABSTOP);
            SendMessageW(campo_, EM_SETCUEBANNER, FALSE, reinterpret_cast<LPARAM>(L"Selecciona obb\\pack00m.bin"));
            elegir_ = control(L"BUTTON", L"Examinar…", BS_OWNERDRAW | WS_TABSTOP, elegir);
            if constexpr (vistaRestauracion) {
                notaRuta_ = control(L"STATIC", L"Selecciona el archivo obb\\pack00m.bin del juego.", SS_NOPREFIX);
            }
            aplicar_ = control(L"BUTTON", vistaRestauracion ? L"Aplicar restauración" : L"Aplicar traducción", BS_OWNERDRAW | WS_TABSTOP, aplicar);
            restaurar_ = control(L"BUTTON", vistaRestauracion ? L"Quitar restauración" : L"Restaurar original", BS_OWNERDRAW | WS_TABSTOP, restaurar);
            aviso_ = control(L"STATIC", vistaRestauracion ? L"Cierra el juego antes de cambiar el modo. Cada modo se prepara una vez."
                : L"Cierra el juego antes de continuar. El instalador guarda una copia de los archivos originales.", SS_NOPREFIX);
            status_ = control(L"STATIC", vistaRestauracion ? L"Selecciona ambos archivos para la primera preparación." :
                (archivos_.empty() ? L"El instalador no contiene un parche integrado." : L"Selecciona el archivo obb\\pack00m.bin para continuar."), SS_NOPREFIX);
            barra_ = control(PROGRESS_CLASSW, L"", PBS_SMOOTH, barraAvance);
            porcentaje_ = control(L"STATIC", L"0 %", SS_RIGHT | SS_NOPREFIX, porcentajeAvance);
            indicador_ = control(L"STATIC", cuadrosActividad[0], SS_CENTER | SS_NOPREFIX, indicadorAvance);
            SendMessageW(barra_, PBM_SETRANGE32, 0, 100);
            SendMessageW(barra_, PBM_SETBARCOLOR, 0, rosa);
            SendMessageW(barra_, PBM_SETBKCOLOR, 0, panel);
            for (auto control : {barra_, porcentaje_, indicador_}) ShowWindow(control, SW_HIDE);
            creditos_ = control(L"STATIC", L"By FaYwell", SS_NOPREFIX);
            asistencia_ = control(L"STATIC", L"IA", SS_NOPREFIX | SS_CENTER | SS_CENTERIMAGE);
            if constexpr (vistaRestauracion) {
                etiquetaModo_ = control(L"STATIC", L"Restauración", SS_NOPREFIX);
                modo_ = control(L"COMBOBOX", L"", CBS_DROPDOWNLIST | WS_VSCROLL | WS_TABSTOP, modoRestauracion);
                for (const auto opcion : {L"Desactivada", L"Gráficos originales de 2005", L"Gráficos sin mosaicos"}) {
                    SendMessageW(modo_, CB_ADDSTRING, 0, reinterpret_cast<LPARAM>(opcion));
                }
                SendMessageW(modo_, CB_SETCURSEL, 0, 0);
                basado_ = control(L"STATIC", creditoRestauracion, SS_NOPREFIX);
                repositorio_ = control(L"BUTTON", L"Take00C", BS_OWNERDRAW | WS_TABSTOP, abrirRepositorio);
            }
            prepararFuentes();
            colocar();
            disponibilidad();
            SetFocus(vistaRestauracion ? elegirLegado_ : elegir_);
            return 0;
        case WM_COMMAND:
#ifdef FATE_PREPARADOR_RESTAURACION
            if (LOWORD(w) == modoRestauracion && HIWORD(w) == CBN_SELCHANGE) {
                disponibilidad();
                return 0;
            }
#endif
            if (HIWORD(w) != BN_CLICKED) break;
            if constexpr (vistaRestauracion) {
                if (LOWORD(w) == abrirRepositorio) {
                    if (reinterpret_cast<INT_PTR>(ShellExecuteW(ventana_, L"open", urlRestauracion, nullptr, nullptr, SW_SHOWNORMAL)) <= 32) {
                        MessageBoxW(ventana_, urlRestauracion, L"No se pudo abrir el enlace", MB_OK | MB_ICONWARNING);
                    }
                    return 0;
                }
                if (LOWORD(w) == elegirLegado) {
                    if (const auto seleccion = elegirArchivo(ventana_, true); !seleccion.empty()) seleccionarLegado(seleccion);
                    return 0;
                }
            }
            if (LOWORD(w) == elegir) {
                if (const auto seleccion = elegirArchivo(ventana_); !seleccion.empty()) {
                    seleccionar(seleccion);
                }
            } else if (LOWORD(w) == aplicar || LOWORD(w) == restaurar) {
                if (LOWORD(w) == restaurar) {
                    operar(fate::Operacion::restaurar);
                } else {
                    operar(instalado_ ? fate::Operacion::reinstalar : fate::Operacion::aplicar);
                }
            }
            return 0;
        case WM_DRAWITEM:
            return dibujarBoton(*reinterpret_cast<const DRAWITEMSTRUCT*>(l));
        case WM_CTLCOLORSTATIC:
        case WM_CTLCOLOREDIT: {
            const auto dc = reinterpret_cast<HDC>(w);
            const auto cont = reinterpret_cast<HWND>(l);
            const bool conPanel = cont == campo_ || cont == campoLegado_ || cont == asistencia_;
            const bool acento = cont == status_ || cont == idioma_ || cont == asistencia_ || cont == notaRuta_;
            const bool atenuado = cont == version_ || cont == aviso_ || cont == creditos_ || cont == notaLegado_ || cont == basado_;
            SetTextColor(dc, acento || cont == indicador_ ? rosa : (atenuado ? secundario : texto));
            SetBkColor(dc, conPanel ? panel : fondo);
            return reinterpret_cast<LRESULT>(conPanel ? pincelPanel_ : pincelFondo_);
        }
        case WM_PAINT: {
            PAINTSTRUCT pintura{};
            const auto dc = BeginPaint(ventana_, &pintura);
            const HBRUSH acento = CreateSolidBrush(rosa);
            const RECT borde{escala(16), escala(33), escala(21), escala(98)};
            FillRect(dc, &borde, acento);
            DeleteObject(acento);
            const RECT divisor{escala(36), escala(119), escala(612), escala(121)};
            const RECT divisorCreditos{escala(36), escala(424 + espacioModos + espacioAvance),
                                       escala(612), escala(425 + espacioModos + espacioAvance)};
            FillRect(dc, &divisor, pincelPanel_);
            FillRect(dc, &divisorCreditos, pincelPanel_);
            EndPaint(ventana_, &pintura);
            return 0;
        }
        case WM_DPICHANGED: {
            dpi_ = HIWORD(w);
            const auto r = reinterpret_cast<const RECT*>(l);
            SetWindowPos(ventana_, nullptr, r->left, r->top, r->right - r->left, r->bottom - r->top, SWP_NOZORDER | SWP_NOACTIVATE);
            prepararFuentes();
            colocar();
            return 0;
        }
        case WM_TIMER:
            if (w == relojAvance && mostrandoAvance_) {
                fotograma_ = (fotograma_ + 1) % static_cast<int>(cuadrosActividad.size());
                SetWindowTextW(indicador_, cuadrosActividad[fotograma_]);
            }
            return 0;
        case avanceListo:
            if (mostrandoAvance_) actualizarAvance(static_cast<int>(w), reinterpret_cast<const wchar_t*>(l));
            return 0;
        case operacionLista: {
            const std::unique_ptr<Resultado> resultado(reinterpret_cast<Resultado*>(l));
            trabajo_.join();
            ocupado_ = false;
            if (mostrandoAvance_) {
                mostrandoAvance_ = false;
                KillTimer(ventana_, relojAvance);
                ShowWindow(indicador_, SW_HIDE);
                if (resultado->correcto) actualizarAvance(100);
            }
            if (resultado->instalado.has_value()) instalado_ = *resultado->instalado;
#ifdef FATE_MOTOR_RESTAURACION
            if (resultado->variante) {
                varianteInstalada_ = *resultado->variante;
                SendMessageW(modo_, CB_SETCURSEL, varianteInstalada_, 0);
            }
            if (resultado->modosPreparados) modosPreparados_ = *resultado->modosPreparados;
#endif
            disponibilidad();
            SetWindowTextW(status_, resultado->detalle.c_str());
            if (!resultado->correcto) MessageBoxW(ventana_, resultado->detalle.c_str(), L"Operación sin completar", MB_OK | MB_ICONWARNING);
            return 0;
        }
        case WM_CLOSE:
            if (ocupado_) return 0;
            DestroyWindow(ventana_);
            return 0;
        case WM_DESTROY:
            PostQuitMessage(0);
            return 0;
        }
        return DefWindowProcW(ventana_, id, w, l);
    }

    static LRESULT CALLBACK recibir(HWND ventana, UINT id, WPARAM w, LPARAM l) {
        if (id == WM_NCCREATE) {
            auto self = static_cast<Ventana*>(reinterpret_cast<const CREATESTRUCTW*>(l)->lpCreateParams);
            self->ventana_ = ventana;
            SetWindowLongPtrW(ventana, GWLP_USERDATA, reinterpret_cast<LONG_PTR>(self));
        }
        auto self = reinterpret_cast<Ventana*>(GetWindowLongPtrW(ventana, GWLP_USERDATA));
        return self ? self->mensaje(id, w, l) : DefWindowProcW(ventana, id, w, l);
    }
};
}

int WINAPI wWinMain(HINSTANCE instancia, HINSTANCE, PWSTR, int mostrar) {
    SetProcessDpiAwarenessContext(DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2);
    const INITCOMMONCONTROLSEX controles{sizeof(INITCOMMONCONTROLSEX), ICC_PROGRESS_CLASS};
    InitCommonControlsEx(&controles);
    const auto com = CoInitializeEx(nullptr, COINIT_APARTMENTTHREADED | COINIT_DISABLE_OLE1DDE);
    int codigo = 0;
    try {
#ifdef FATE_PILOTO
        int cantidad = 0;
        const auto argumentos = CommandLineToArgvW(GetCommandLineW(), &cantidad);
        if (argumentos && cantidad == 3) {
            const std::wstring_view modo(argumentos[1]);
            if (modo == L"--prueba-aplicar" || modo == L"--prueba-restaurar") {
                const fs::path ruta(argumentos[2]);
                const auto operacion = modo == L"--prueba-aplicar" ? fate::Operacion::aplicar : fate::Operacion::restaurar;
                LocalFree(argumentos);
                const auto archivos = archivosIncluidos(instancia);
                fate::ejecutar(ruta, archivos, operacion);
                if (SUCCEEDED(com)) CoUninitialize();
                return 0;
            }
        }
        if (argumentos) LocalFree(argumentos);
#endif
#if defined(FATE_MOTOR_RESTAURACION) && defined(FATE_VISTA_RESTAURACION)
        int cantidad = 0;
        const auto argv = CommandLineToArgvW(GetCommandLineW(), &cantidad);
        if (argv && cantidad >= 5 && std::wstring_view(argv[1]) == L"--prueba-motor") {
            const fs::path informe(argv[2]);
            const std::vector<std::wstring> opciones(argv + 3, argv + cantidad);
            LocalFree(argv);
            std::ofstream salida(informe, std::ios::binary);
            try {
                const auto respuesta = fate::ejecutarMotorRestauracion(instancia, opciones);
                salida << respuesta.estado << '\n' << respuesta.detalle;
                codigo = respuesta.correcta && salida ? 0 : 1;
            } catch (const std::exception& error) {
                salida << "error\n" << error.what();
                codigo = 1;
            }
            if (SUCCEEDED(com)) CoUninitialize();
            return codigo;
        }
        if (argv) LocalFree(argv);
#endif
        Ventana interfaz(instancia);
        const auto ventana = interfaz.crear(mostrar);
        if (!ventana) throw std::runtime_error("No se pudo abrir la ventana del instalador.");
        MSG mensaje{};
        BOOL estado = 0;
        while ((estado = GetMessageW(&mensaje, nullptr, 0, 0)) > 0) {
            if (!IsDialogMessageW(ventana, &mensaje)) {
                TranslateMessage(&mensaje);
                DispatchMessageW(&mensaje);
            }
        }
        codigo = estado < 0 ? 1 : static_cast<int>(mensaje.wParam);
    } catch (const std::exception& error) {
#ifndef FATE_PILOTO
        const auto mensaje = textoWindows(error.what());
        MessageBoxW(nullptr, mensaje.c_str(), L"Instalador de Fate/hollow ataraxia", MB_OK | MB_ICONERROR);
#else
        OutputDebugStringA(error.what());
#endif
        codigo = 1;
    }
    if (SUCCEEDED(com)) CoUninitialize();
    return codigo;
}
