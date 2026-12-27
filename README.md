# WinLiveWall

MVP de fondo animado para Windows 10/11. Descarga videos compatibles con yt-dlp y
los reproduce detrás de los iconos del escritorio mediante WorkerW y libmpv.

## Requisitos

- Windows 10/11 y Python 3.11 o posterior.
- Dependencias Python: `python -m pip install -r requirements.txt`.
# Instalar dependencias
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
- **libmpv para Windows**: `python-mpv` es un wrapper y no incluye la DLL
  `mpv-2.dll`. Instala una compilación compatible de mpv y agrega su carpeta al
  `PATH` antes de iniciar la aplicación.
- `ffmpeg.exe` junto al proyecto/ejecutable o FFmpeg en el `PATH` para combinar
  pistas de video/audio cuando sea necesario.

## Ejecutar

Desde esta carpeta, ejecuta `python main.py`. La aplicación aparece en la
bandeja del sistema al cerrar su ventana. Los videos y miniaturas se guardan en
`wallpapers/`; `config.json` conserva el último fondo y permite restaurarlo al
abrir la aplicación.

El MVP reproduce el fondo en la pantalla principal. El acceso a ciertos videos
puede depender de las restricciones y autenticación del servicio de origen.

## Importar videos locales

Usa **Importar video** para seleccionar uno o varios archivos `.mp4`, `.mkv`,
`.webm`, `.mov` o `.avi`, o arrástralos desde el Explorador de Windows a la
ventana. La importación se ejecuta en segundo plano, copia los videos a
`wallpapers/` y genera miniaturas con FFmpeg cuando está disponible. Si el
nombre ya existe, se conserva el video anterior y se importa con un sufijo
numérico.

La opción **Pausar automáticamente en pantalla completa / maximizado** viene
activada por defecto. Se comprueba la ventana activa cada segundo y se puede
cambiar desde la ventana principal; el estado queda guardado en `config.json`.
Si pausas el fondo manualmente, el monitor automático no lo reanudará.

## Empaquetado `--onedir`

La carpeta del ejecutable se usa como raíz de datos: coloca allí
`libmpv-2.dll` y, opcionalmente, `ffmpeg.exe`. Si no se encuentra el FFmpeg
local, yt-dlp buscará el ejecutable en el `PATH` del sistema. Instala PyInstaller
en el entorno de desarrollo y genera la distribución con:

```powershell
python -m pip install pyinstaller
pyinstaller --noconfirm --onedir --windowed --name WinLiveWall --hidden-import mpv --add-binary "libmpv-2.dll;." --add-binary "ffmpeg.exe;." main.py
```

El comando presupone que ambos binarios están en la carpeta del proyecto.
`config.json` y `wallpapers/` se crean o utilizan junto a `WinLiveWall.exe`;
asegúrate de que esa carpeta permita escritura. La pausa automática reduce la
actividad del reproductor cuando otra aplicación maximizada o en pantalla
completa ocupa el monitor principal.

##Paginas recomendadas:
https://motionbgs.com/
https://wallsflow.com/
