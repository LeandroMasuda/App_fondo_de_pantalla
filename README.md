# WinLiveWall

MVP de fondo animado para Windows 10/11. Descarga videos compatibles con yt-dlp y
los reproduce detrás de los iconos del escritorio mediante WorkerW y libmpv.

## Requisitos

- Windows 10/11 y Python 3.11 o posterior.
- Dependencias Python: `python -m pip install -r requirements.txt`.
- **libmpv para Windows**: `python-mpv` es un wrapper y no incluye la DLL
  `mpv-2.dll`. Instala una compilación compatible de mpv y agrega su carpeta al
  `PATH` antes de iniciar la aplicación.
- FFmpeg en el `PATH` para combinar pistas de video/audio cuando sea necesario.

## Ejecutar

Desde esta carpeta, ejecuta `python main.py`. La aplicación aparece en la
bandeja del sistema al cerrar su ventana. Los videos y miniaturas se guardan en
`wallpapers/`; `config.json` conserva el último fondo y permite restaurarlo al
abrir la aplicación.

El MVP reproduce el fondo en la pantalla principal. El acceso a ciertos videos
puede depender de las restricciones y autenticación del servicio de origen.
