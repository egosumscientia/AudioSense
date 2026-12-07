# johnston1988 — Johnston (1988)

| Campo | Valor |
|---|---|
| Autor | J. D. Johnston |
| Título | Transform Coding of Audio Signals Using Perceptual Noise Criteria |
| Año | 1988 |
| Medio | IEEE Journal on Selected Areas in Communications, 6(2), 314–332 |
| DOI | 10.1109/49.608 |
| Licencia | IEEE copyright; todos los derechos reservados |
| Redistribución | Solo ficha y enlace; no se incluye el documento |

## Aporta

Medida de planaridad espectral (spectral flatness) como razón entre media geométrica y aritmética de la potencia espectral; valores altos indican espectro tipo ruido y bajos contenido tonal. Fundamenta `dsp.spectral_flatness` y `features_advanced.spectral_features`.

## No aporta

Johnston aplica la medida en bandas perceptuales; AudioSense usa una simplificación de banda completa. No se declara equivalencia perceptual ni validación de umbrales.
