import io
import json
import shutil
import sys
from dataclasses import asdict, dataclass
from typing import ClassVar
from pathlib import Path

import numpy as np
from PIL import Image, ImageFilter

SUPPORTED_EXTENSIONS = {'.jpg', '.jpeg', '.png', '.bmp', '.tiff', '.tif'}


@dataclass
class ProcessConfig:
    target_width: int = 640
    target_height: int = 480
    target_dpi: int = 300
    min_size_bytes: int = 20 * 1024
    max_size_bytes: int = 300 * 1024
    quality_start: int = 85
    quality_min: int = 10
    quality_max: int = 95
    quality_step: int = 5
    max_upscale_factor: float = 3.0
    blur_check_enabled: bool = True
    blur_threshold: float = 50.0
    output_format: str = 'JPEG'

    _CONFIG_PATH: ClassVar[Path] = (
        Path(sys.executable).parent if getattr(sys, 'frozen', False)
        else Path(__file__).parent
    ) / 'config.json'

    def save(self) -> None:
        self._CONFIG_PATH.write_text(json.dumps(asdict(self), indent=2))

    @classmethod
    def load(cls) -> 'ProcessConfig':
        try:
            data = json.loads(cls._CONFIG_PATH.read_text())
            fields = {f.name for f in cls.__dataclass_fields__.values()}
            return cls(**{k: v for k, v in data.items() if k in fields})
        except Exception:
            return cls()


def scan_folder(folder_path: str) -> list:
    excluded = {'orig_ok', 'resultados_ok', 'orig_mal'}
    base = Path(folder_path)
    results = []
    for entry in base.iterdir():
        if entry.is_file() and entry.suffix.lower() in SUPPORTED_EXTENSIONS:
            if entry.parent.name.lower() not in excluded:
                results.append(str(entry))
    return sorted(results)


def ensure_output_dirs(folder_path: str):
    base = Path(folder_path)
    dirs = base / 'orig_ok', base / 'resultados_ok', base / 'orig_mal'
    for d in dirs:
        d.mkdir(exist_ok=True)
    return dirs


def _check_blur(img: Image.Image, config: ProcessConfig) -> None:
    gray = img.convert('L')
    edges = gray.filter(ImageFilter.FIND_EDGES)
    variance = float(np.array(edges).var())
    if variance < config.blur_threshold:
        raise ValueError(
            f'Imagen demasiado borrosa (nitidez: {variance:.1f}, '
            f'mínimo requerido: {config.blur_threshold:.1f})'
        )


def resize_and_pad(img: Image.Image, config: ProcessConfig) -> Image.Image:
    src_w, src_h = img.size
    scale = min(config.target_width / src_w, config.target_height / src_h)

    if scale > config.max_upscale_factor:
        raise ValueError(
            f'Imagen demasiado pequeña para ampliar sin perder calidad '
            f'({src_w}x{src_h} -> {config.target_width}x{config.target_height}, '
            f'factor={scale:.1f}x, max={config.max_upscale_factor}x)'
        )

    img = img.convert('RGB')
    new_w = int(src_w * scale)
    new_h = int(src_h * scale)
    resized = img.resize((new_w, new_h), Image.LANCZOS)
    canvas = Image.new('RGB', (config.target_width, config.target_height), (255, 255, 255))
    offset_x = (config.target_width - new_w) // 2
    offset_y = (config.target_height - new_h) // 2
    canvas.paste(resized, (offset_x, offset_y))
    return canvas


def tune_quality(img: Image.Image, config: ProcessConfig):
    def encode(q: int) -> bytes:
        buf = io.BytesIO()
        img.save(buf, format='JPEG', quality=q,
                 dpi=(config.target_dpi, config.target_dpi))
        return buf.getvalue()

    quality = config.quality_start
    data = encode(quality)

    while len(data) > config.max_size_bytes and quality > config.quality_min:
        quality -= config.quality_step
        data = encode(quality)

    while len(data) < config.min_size_bytes and quality < config.quality_max:
        quality += config.quality_step
        data = encode(quality)

    size_kb = len(data) / 1024
    if not (config.min_size_bytes <= len(data) <= config.max_size_bytes):
        raise ValueError(
            f'No se puede ajustar la imagen al rango {config.min_size_bytes // 1024}–'
            f'{config.max_size_bytes // 1024} KB '
            f'(resultado: {size_kb:.1f} KB con calidad={quality})'
        )

    return data, quality


def _encode_png(img: Image.Image, config: ProcessConfig):
    buf = io.BytesIO()
    img.save(buf, format='PNG', dpi=(config.target_dpi, config.target_dpi))
    data = buf.getvalue()
    if len(data) > config.max_size_bytes:
        raise ValueError(
            f'La salida PNG es {len(data) / 1024:.1f} KB, supera el límite de '
            f'{config.max_size_bytes // 1024} KB — use formato JPEG'
        )
    return data, 0


def _unique_path(directory: Path, stem: str, suffix: str) -> Path:
    candidate = directory / (stem + suffix)
    counter = 1
    while candidate.exists():
        candidate = directory / f'{stem}_{counter}{suffix}'
        counter += 1
    return candidate


def process_single_file(
    src_path: str,
    processed_dir: Path,
    ok_dir: Path,
    errors_dir: Path,
    config: ProcessConfig,
) -> dict:
    src = Path(src_path)
    stem = src.stem
    out_suffix = '.png' if config.output_format == 'PNG' else '.jpg'

    try:
        img = Image.open(src_path)
        img.load()

        if config.blur_check_enabled:
            _check_blur(img, config)

        processed = resize_and_pad(img, config)

        if config.output_format == 'PNG':
            data, quality = _encode_png(processed, config)
        else:
            data, quality = tune_quality(processed, config)

        ok_path = _unique_path(ok_dir, stem, out_suffix)
        ok_path.write_bytes(data)

        dest_processed = _unique_path(processed_dir, stem, src.suffix)
        shutil.move(str(src), str(dest_processed))

        return {
            'src': src_path,
            'filename': src.name,
            'success': True,
            'dest': str(ok_path),
            'quality': quality,
            'size_kb': len(data) / 1024,
            'error': '',
        }

    except Exception as e:
        dest_errors = _unique_path(errors_dir, stem, src.suffix)
        try:
            shutil.move(str(src), str(dest_errors))
        except Exception:
            pass

        return {
            'src': src_path,
            'filename': src.name,
            'success': False,
            'dest': str(dest_errors),
            'quality': 0,
            'size_kb': 0.0,
            'error': f'{type(e).__name__}: {e}',
        }
