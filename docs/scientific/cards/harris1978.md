# harris1978 — Harris (1978)

| Campo | Valor |
|---|---|
| Autores | F. J. Harris |
| Título | On the use of windows for harmonic analysis with the discrete Fourier transform |
| Año | 1978 |
| Medio | Proceedings of the IEEE, 66(1), 51–83 |
| DOI | 10.1109/PROC.1978.10837 |
| Procedencia | IEEE Xplore / DOI |
| Licencia | IEEE copyright; todos los derechos reservados |
| Redistribución | Solo ficha y enlace; no se incluye el documento |

## Aporta

Catálogo y análisis de ventanas (Hann, Hamming, Blackman y otras): lóbulos, fuga espectral, resolución y selección para análisis armónico. Fundamenta `spectral.get_window_values` y el uso de ventanas periódicas en FFT/Welch/STFT.

## No aporta

No especifica la normalización de amplitud/potencia de AudioSense ni valida sus umbrales heurísticos. Las ventanas periódicas de SciPy son una variante DFT-even; no son idénticas a las definiciones simétricas de algunos libros.
