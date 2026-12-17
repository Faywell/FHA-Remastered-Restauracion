#pragma once

#include <windows.h>
#include <string>
#include <vector>
#include "motor_instalador.hpp"

namespace fate {
struct RespuestaRestauracion {
    bool correcta;
    std::string estado;
    std::string detalle;
};

RespuestaRestauracion ejecutarMotorRestauracion(HINSTANCE modulo, const std::vector<std::wstring>& argumentos,
                                                const Avance& informar = {});
}
