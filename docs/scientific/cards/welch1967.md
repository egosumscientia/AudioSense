# welch1967 — Welch (1967)

| Campo | Valor |
|---|---|
| Autores | P. D. Welch |
| Título | The use of fast Fourier transform for the estimation of power spectra: A method based on time averaging over short, modified periodograms |
| Año | 1967 |
| Medio | IEEE Transactions on Audio and Electroacoustics, 15(2), 70–73 |
| DOI | 10.1109/TAU.1967.1161901 |
| Procedencia | IEEE Xplore / DOI |
| Licencia | IEEE copyright; todos los derechos reservados |
| Redistribución | Solo ficha y enlace; no se incluye el documento |

## Aporta

Método de estimación de densidad espectral por promediado de periodogramas de segmentos cortos con ventana y solapamiento. Fundamenta `spectral.welch_psd`, la segmentación, el promediado y la resolución `sr/nperseg`.

## No aporta

No valida los parámetros concretos elegidos en AudioSense ni la implementación SciPy utilizada. No demuestra detección, diagnóstico ni calibración física.
