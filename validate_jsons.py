# step1_validate_jsons.py
import json
from pathlib import Path

# === CONFIG ===
DATA_DIR = Path("data")  # carpeta donde están tus JSONs
OUTPUT_DIR = Path("filtered")
OUTPUT_DIR.mkdir(exist_ok=True)

# Claves esperadas por tipo
EXPECTED_KEYS = {
    "pccomponentes_procesadores"     : {"categoria","nombre","marca","precio","enlace","socket","frecuencia_base_ghz","frecuencia_turbo_ghz","nucleos_estimados","filtro_aplicado"},
    "pccomponentes_placas-base"      : {"categoria","nombre","marca","precio","enlace","tamanio_placa","socket","chipset","wifi","bluetooth","rgb","filtro_aplicado"},
    "pccomponentes_tarjetas-graficas": {"categoria","nombre","marca","precio","enlace","vram_gb","tipo_memoria","modelo_gpu","dlss","fsr","ray_tracing","filtro_aplicado"},
    "pccomponentes_memorias-ram"     : {"categoria","nombre","marca","precio","enlace","tipo_ram","capacidad_gb","velocidad_mhz","latencia_cl","rgb", "filtro_aplicado"},
    "pccomponentes_discos-duros"     : {"categoria","nombre","marca","precio","enlace","tipo_disco","capacidad_tb","capacidad_gb","velocidad_mbs","interfaz","tipo_almacenamiento","filtro_aplicado"},
    "pccomponentes_cajas-pc"         : {"categoria","nombre","marca","precio","enlace","tamanio_max","ventiladores_incluidos","rgb","cristal_templado","usb","filtro_aplicado"}
}

def load_json(file_path):
    try:
        with open(file_path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception as e:
        print(f"⚠️ Error al cargar {file_path.name}: {e}")
        return []

def validate_entries(category, items):
    valid, invalid = [], []
    expected = EXPECTED_KEYS[category]
    for item in items:
        keys = set(item.keys())
        if expected.issubset(keys):
            valid.append(item)
        else:
            item["_missing_keys"] = list(expected - keys)
            invalid.append(item)
    return valid, invalid

# === MAIN ===
for cat, expected_keys in EXPECTED_KEYS.items():
    file_path = DATA_DIR / f"{cat}.json"
    print(f"leyendo {file_path.name}")
    if not file_path.exists():
        print(f"❌ No se encontró {file_path.name}, lo salto.")
        continue

    data = load_json(file_path)
    valid, invalid = validate_entries(cat, data)

    print(f"\n✅ {cat.upper()} - válidos: {len(valid)}, inválidos: {len(invalid)}")

    with open(OUTPUT_DIR / f"{cat}_valid.json", "w", encoding="utf-8") as f:
        json.dump(valid, f, ensure_ascii=False, indent=2)

    with open(OUTPUT_DIR / f"{cat}_invalid.json", "w", encoding="utf-8") as f:
        json.dump(invalid, f, ensure_ascii=False, indent=2)
