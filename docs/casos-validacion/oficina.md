# Caso de validación: oficina (examples/oficina.json)

Red de impulsión circular de galvanizado: UTA y 7 difusores manuales de 350 m³/h con 20 Pa de
pérdida propia cada uno. Criterio: fricción ≤ 1,0 Pa/m, v máx tronco 7,0 m/s, ramal 4,5 m/s,
20 °C. Lo prueban `test_example_is_validated_with_smacna` (motor) y
`test_demo_network_calculates` (interfaz).

Reproducir: `python -m redaire examples/oficina.json`

## Resultado global

| Magnitud | Valor |
|---|---:|
| Caudal total | 2450 m³/h |
| Camino crítico | T1 → T6 → D1 (y D2, simétrico) |
| ΔP del camino crítico | **48,3 Pa** |
| Estado | CÁLCULO VALIDADO |

## Comprobación a mano del camino crítico

Aire a 20 °C: ρ = 101 325 / (287,05 × 293,15) = **1,204 kg/m³**; μ = 1,813·10⁻⁵ Pa·s.

### Tramo T1 (salida de la UTA, 2450 m³/h, 3,00 m)

Elección de diámetro (primer Ø que cumple v ≤ 7,0 m/s y R ≤ 1,0 Pa/m):

| Ø | v = Q/A | R | ¿Cumple? |
|---|---:|---:|---|
| 355 | 2450/3600/(π·0,355²/4) = 6,88 m/s | 1,44 Pa/m | No (R) |
| **400** | 2450/3600/(π·0,400²/4) = **5,42 m/s** | **0,80 Pa/m** | Sí |

Fricción con Ø400: Re = 1,204·5,416·0,400/1,813·10⁻⁵ = 143 843; ε/D = 0,09/400;
Colebrook → f = 0,01807; R = f/D·ρv²/2 = 0,01807/0,400 × 1,204·5,416²/2 = **0,798 Pa/m**.
ΔP fricción = 0,798 × 3,00 = **2,39 Pa**. T1 no tiene piezas (sale recto de la UTA).

### Tramo T6 (ramal al difusor D1, 350 m³/h, 2,00 m)

- Ø200 (ramal, v máx 4,5): v = 350/3600/(π·0,2²/4) = **3,09 m/s**; R = **0,669 Pa/m**
  (Re = 41 098, f = 0,02321); ΔP fricción = 0,669 × 2,00 = **1,34 Pa**.
- Derivación A2 en N2, ramal a 90°, SMACNA 1990 Tabla 14-14A:
  Qb/Qc = 350/2450 = 0,143; Ab/Ac = (200/400)² = 0,25 → C = 1,393 referido a la velocidad del
  tronco (5,416 m/s). Pasado a la velocidad de salida: K = 1,393 × (5,416/3,095)² = 1,393 ×
  3,0625 = **4,266**. Pv salida = 1,204 × 3,095²/2 = 5,766 Pa → ΔP = 4,266 × 5,766 = **24,60 Pa**.
- ΔP T6 = 1,34 + 24,60 = **25,93 Pa**.

### Terminal D1

ΔP = 2,39 (T1) + 25,93 (T6) + 20 (propia) = **48,32 Pa** ✔ (coincide con el programa: 48,3).

## Equilibrado (exceso a regular)

| Difusor | ΔP total (Pa) | Exceso (Pa) |
|---|---:|---:|
| D1, D2 | 48,33 | 0 (críticos) |
| D3, D4 | 45,78 | 2,55 |
| D5, D6 | 44,32 | 4,01 |
| D7 | 36,45 | 11,87 |

## Medición

UNE 100717 (circular): 29,3 ml en total, desglosados por diámetro en la pestaña *Piezas UNE* y
en el BC3 (`python -m redaire examples/oficina.json --bc3 oficina.bc3`).
