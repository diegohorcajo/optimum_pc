import json
import os
import pulp

# === CONFIGURACIÓN ===
DATA_DIR = "data"   # carpeta donde tienes tus JSONs
BUDGET = 10000       # ejemplo: presupuesto máximo en euros

# --- CONFIGURACIÓN AVANZADA ---
FORCE_SOCKET = "AM5"          # Ej: "AM5", "AM4", "LGA1700". 
                              # Pon "" (vacío) o None para no forzar.
MAX_STORAGE_GB = 5000         # Límite físico (ej: 2000GB = 2TB)
MAX_RAM_GB     = 9999         # Límite físico (ej: 64GB)
MIN_CASE_PRICE = 100         # Precio mínimo de la caja


# === RESTRICCIONES PERSONALIZADAS ===
MIN_RAM_GB = 16               # cantidad mínima de RAM (ej: 16GB)
MIN_STORAGE_GB = 1000         # almacenamiento mínimo (ej: 1000GB)
REQUIRES_RTX = False          # si quieres forzar una GPU con Ray Tracing

# --- NUEVO: PERFILES DE PRESUPUESTO (% del total) ---
# Define un rango (min, max) de porcentaje del presupuesto para cada componente.
# Usa (None, None) o (0, None) para no aplicar límites.
#
# EJEMPLO "GAMING" (Prioriza GPU):
BUDGET_ALLOCATION = {
    "CPU":  (None, 0.25), # 15%-25% para CPU
    "GPU":  (None, None), # 30%-50% para GPU
    "RAM":  (None, 0.15), # 5%-15% para RAM
    "DISK": (None, None), # Sin límite
    "MOBO": (None, 0.15), # Máximo 15%
    "CASE": (None, 0.10), # Máximo 10%
}
#
# EJEMPLO "WORKSTATION" (Prioriza CPU y RAM):
# BUDGET_ALLOCATION = {
#     "CPU":  (0.25, 0.40), # 25%-40% para CPU
#     "GPU":  (0.20, 0.35), # 20%-35% para GPU
#     "RAM":  (0.15, 0.25), # 15%-25% para RAM
#     "DISK": (None, None), # Sin límite
#     "MOBO": (None, 0.15), # Máximo 15%
#     "CASE": (None, 0.10), # Máximo 10%
# }
#
# Perfil por defecto (desactivado)
# BUDGET_ALLOCATION = {
#     "CPU":  (None, None),
#     "GPU":  (None, None),
#     "RAM":  (None, None),
#     "DISK": (None, None),
#     "MOBO": (None, None),
#     "CASE": (None, None),
# }

# === PESOS POR COMPONENTE ===
WEIGHT_CPU  = 1.0
WEIGHT_GPU  = 2.0   # le damos más importancia a la gráfica
WEIGHT_RAM  = 0.8
WEIGHT_DISK = 0.5
WEIGHT_MOBO = 0.3   # Puntuación para extras de la placa
WEIGHT_CASE = 0.5   # Puntuación para extras de la caja

# --- Jerarquía de tamaños de Placa/Caja ---
SIZE_HIERARCHY = { "E-ATX": 4, "ATX": 3, "Micro-ATX": 2, "Mini-ITX": 1 }

# --- Funciones de acceso seguro a datos ---
def safe_get(item, key, default=0.0):
    val = item.get(key)
    if val is None: return default
    try: return float(val)
    except (ValueError, TypeError): return default

def get_disk_gb(disk):
    gb = safe_get(disk, "capacidad_gb")
    tb = safe_get(disk, "capacidad_tb")
    if gb > 0: return gb
    if tb > 0: return tb * 1000
    return 0.0

# === FUNCIÓN DE PUNTUACIÓN (Robustas) ===
def score_cpu(cpu):
    base = safe_get(cpu, "frecuencia_base_ghz")
    turbo = safe_get(cpu, "frecuencia_turbo_ghz", default=base)
    ncores = safe_get(cpu, "nucleos_estimados", default=4)
    return 2 * base + turbo + 0.5 * ncores

def score_gpu(gpu):
    score = safe_get(gpu, "vram_gb", default=6)
    if gpu.get("dlss"): score += 5
    if gpu.get("ray_tracing"): score += 3
    tipo_mem = gpu.get("tipo_memoria", "")
    if "GDDR7" in tipo_mem: score += 4
    elif "GDDR6" in tipo_mem: score += 2
    return score

# --- MODIFICADO: Puntuación de RAM con Rendimiento Decreciente ---
def score_ram(ram):
    vel_ram = safe_get(ram, "velocidad_mhz", default=2400)
    capacidad = safe_get(ram, "capacidad_gb", default=8)
    
    # Puntuación de capacidad "saturada"
    cap_score = 0
    if capacidad >= 64:
        cap_score = 10  # 64GB+ da 10 puntos
    elif capacidad >= 32:
        cap_score = 9   # 32GB da 9 puntos
    elif capacidad >= 16:
        cap_score = 7   # 16GB da 7 puntos
    else:
        cap_score = capacidad / 4 # Penaliza mucho por debajo de 16
    
    # Puntuación final: capacidad + velocidad + tipo
    score = cap_score + (vel_ram / 1000)
    if "DDR5" in ram.get("tipo_ram", ""): 
        score += 2
    return score

def score_disk(disk):
    vel_disk = safe_get(disk, "velocidad_mbs", default=180)
    cap_gb = get_disk_gb(disk)
    score = (cap_gb / 100) + (vel_disk / 1000)
    if "SSD" in disk.get("tipo_disco", ""): score += 3
    return score

def score_mobo(mobo):
    score = 0
    if mobo.get("wifi"): score += 1
    if mobo.get("bluetooth"): score += 1
    if mobo.get("rgb"): score += 0.5
    return score

def score_case(case):
    score = safe_get(case, "ventiladores_incluidos", default=1)
    if case.get("cristal_templado"): score += 1
    if case.get("rgb"): score += 0.5
    return score

# === CARGAR DATOS ===
def load_json(filename):
    try:
        with open(os.path.join(DATA_DIR, filename), "r", encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        print(f"Error: No se encontró el archivo {filename} en la carpeta {DATA_DIR}")
        return []

cpus = load_json("pccomponentes_procesadores.json")
gpus = load_json("pccomponentes_tarjetas-graficas.json")
rams = load_json("pccomponentes_memorias-ram.json")
disks = load_json("pccomponentes_discos-duros.json")
mobos = load_json("pccomponentes_placas-base.json")
cases = load_json("pccomponentes_cajas-pc.json")

def safe_price(item):
    precio = item.get("precio") 
    if precio is None: return 999999.0
    try: return float(precio)
    except (ValueError, TypeError): return 999999.0

# === MODELO ===
model = pulp.LpProblem("PC_Optimizer", pulp.LpMaximize)

# Variables binarias
x_cpu  = pulp.LpVariable.dicts("CPU",  range(len(cpus)),  cat="Binary")
x_gpu  = pulp.LpVariable.dicts("GPU",  range(len(gpus)),  cat="Binary")
x_ram  = pulp.LpVariable.dicts("RAM",  range(len(rams)),  cat="Binary")
x_disk = pulp.LpVariable.dicts("DISK", range(len(disks)), cat="Binary")
x_mobo = pulp.LpVariable.dicts("MOBO", range(len(mobos)), cat="Binary")
x_case = pulp.LpVariable.dicts("CASE", range(len(cases)), cat="Binary")

# === FUNCIÓN OBJETIVO ===
model += pulp.lpSum([
    WEIGHT_CPU  * x_cpu[i]  * score_cpu(cpus[i])  for i in range(len(cpus))
] + [
    WEIGHT_GPU  * x_gpu[i]  * score_gpu(gpus[i])  for i in range(len(gpus))
] + [
    WEIGHT_RAM  * x_ram[i]  * score_ram(rams[i])  for i in range(len(rams))
] + [
    WEIGHT_DISK * x_disk[i] * score_disk(disks[i]) for i in range(len(disks))
] + [
    WEIGHT_MOBO * x_mobo[i] * score_mobo(mobos[i]) for i in range(len(mobos))
] + [
    WEIGHT_CASE * x_case[i] * score_case(cases[i]) for i in range(len(cases))
])

# === RESTRICCIONES ===

# 1 de cada tipo
model += pulp.lpSum(x_cpu[i] for i in range(len(cpus))) == 1
model += pulp.lpSum(x_gpu[i] for i in range(len(gpus))) == 1
model += pulp.lpSum(x_ram[i] for i in range(len(rams))) == 1
model += pulp.lpSum(x_disk[i] for i in range(len(disks))) == 1
model += pulp.lpSum(x_mobo[i] for i in range(len(mobos))) == 1
model += pulp.lpSum(x_case[i] for i in range(len(cases))) == 1

# Presupuesto total
total_cost_expr = pulp.lpSum([
    x_cpu[i]  * safe_price(cpus[i])  for i in range(len(cpus))
] + [
    x_gpu[i]  * safe_price(gpus[i])  for i in range(len(gpus))
] + [
    x_ram[i]  * safe_price(rams[i])  for i in range(len(rams))
] + [
    x_disk[i] * safe_price(disks[i]) for i in range(len(disks))
] + [
    x_mobo[i] * safe_price(mobos[i]) for i in range(len(mobos))
] + [
    x_case[i] * safe_price(cases[i]) for i in range(len(cases))
])
model += total_cost_expr <= BUDGET

# --- Lógica de Sockets ---
if FORCE_SOCKET:
    print(f"\n--- INFO: Forzando socket a {FORCE_SOCKET} ---")
    for i, cpu in enumerate(cpus):
        if cpu.get("socket") != FORCE_SOCKET: model += x_cpu[i] == 0
    for i, mobo in enumerate(mobos):
        if mobo.get("socket") != FORCE_SOCKET: model += x_mobo[i] == 0
else:
    print("\n--- INFO: Verificando compatibilidad de sockets (N vs M) ---")
    for ci, cpu in enumerate(cpus):
        cpu_socket = cpu.get("socket")
        if not cpu_socket: continue 
        for mi, mobo in enumerate(mobos):
            if cpu_socket != mobo.get("socket"):
                model += x_cpu[ci] + x_mobo[mi] <= 1

# --- Compatibilidad Tamaño Placa <-> Caja ---
print("\n--- INFO: Verificando compatibilidad de tamaños (Placa vs Caja) ---")
for mi, mobo in enumerate(mobos):
    mobo_size_num = SIZE_HIERARCHY.get(mobo.get("tamanio_placa"), 0)
    if mobo_size_num == 0: continue 
    for ci, case in enumerate(cases):
        case_size_num = SIZE_HIERARCHY.get(case.get("tamanio_max"), 0)
        if case_size_num == 0: continue
        if mobo_size_num > case_size_num: # Placa más grande que la caja
            model += x_mobo[mi] + x_case[ci] <= 1

# === RESTRICCIONES PERSONALIZADAS ===

# --- Límites Físicos ---
model += pulp.lpSum(
    x_ram[i] * safe_get(rams[i], "capacidad_gb") for i in range(len(rams))
) >= MIN_RAM_GB, "Min_RAM"

model += pulp.lpSum(
    x_disk[i] * get_disk_gb(disks[i]) for i in range(len(disks))
) >= MIN_STORAGE_GB, "Min_Storage"

if MAX_RAM_GB and MAX_RAM_GB > 0:
    model += pulp.lpSum(
        x_ram[i] * safe_get(rams[i], "capacidad_gb") for i in range(len(rams))
    ) <= MAX_RAM_GB, "Max_RAM"

if MAX_STORAGE_GB and MAX_STORAGE_GB > 0:
    model += pulp.lpSum(
        x_disk[i] * get_disk_gb(disks[i]) for i in range(len(disks))
    ) <= MAX_STORAGE_GB, "Max_Storage"

if MIN_CASE_PRICE and MIN_CASE_PRICE > 0:
    model += pulp.lpSum(
        x_case[i] * safe_price(cases[i]) for i in range(len(cases))
    ) >= MIN_CASE_PRICE, "Min_Case_Price"

# --- NUEVO: Límites de Presupuesto por Componente ---
def add_budget_constraint(component_name, vars_list, items_list):
    global model
    key = component_name.upper()
    if key not in BUDGET_ALLOCATION: return

    min_pct, max_pct = BUDGET_ALLOCATION[key]
    cost_expr = pulp.lpSum(vars_list[i] * safe_price(items_list[i]) for i in range(len(items_list)))
    
    if min_pct and min_pct > 0:
        model += cost_expr >= BUDGET * min_pct, f"{key}_Min_Budget"
        print(f"--- INFO: Aplicando {key} Min Cost >= {BUDGET * min_pct:.2f} € ---")
        
    if max_pct and max_pct > 0:
        model += cost_expr <= BUDGET * max_pct, f"{key}_Max_Budget"
        print(f"--- INFO: Aplicando {key} Max Cost <= {BUDGET * max_pct:.2f} € ---")

add_budget_constraint("CPU",  x_cpu,  cpus)
add_budget_constraint("GPU",  x_gpu,  gpus)
add_budget_constraint("RAM",  x_ram,  rams)
add_budget_constraint("DISK", x_disk, disks)
add_budget_constraint("MOBO", x_mobo, mobos)
add_budget_constraint("CASE", x_case, cases)


# === RESOLVER ===
if not all([cpus, gpus, rams, disks, mobos, cases]):
    print("\nError fatal: Faltan archivos JSON o están vacíos. No se puede resolver.")
else:
    model.solve(pulp.PULP_CBC_CMD(msg=True))

    # === MOSTRAR RESULTADOS ===
    print("\n--- RESULTADOS ---")
    print("Estado:", pulp.LpStatus[model.status])
    
    if pulp.LpStatus[model.status] == "Optimal":
        print(f"Puntuación total: {pulp.value(model.objective):.2f}")
        
        def print_selected(x, items, label):
            for i in range(len(items)):
                if pulp.value(x[i]) == 1:
                    item = items[i]
                    nombre = item.get('nombre', 'Nombre Desconocido')
                    precio = item.get('precio')
                    precio_str = f"{precio} €" if precio is not None else "N/A €"
                    print(f"{label}: {nombre} ({precio_str})")
                    try: return float(precio)
                    except (ValueError, TypeError, AttributeError): return 0.0
            print(f"{label}: ¡No se seleccionó ningún componente!")
            return 0.0

        total_cost = 0.0
        total_cost += print_selected(x_cpu,  cpus,  "CPU")
        total_cost += print_selected(x_gpu,  gpus,  "GPU")
        total_cost += print_selected(x_ram,  rams,  "RAM")
        total_cost += print_selected(x_disk, disks, "Disco")
        total_cost += print_selected(x_mobo, mobos, "Placa base")
        total_cost += print_selected(x_case, cases, "Caja")
        
        print("--------------------")
        print(f"Coste Total: {total_cost:.2f} € (Presupuesto: {BUDGET} €)")
    
    elif pulp.LpStatus[model.status] == "Infeasible":
        print("\n--- NO SE ENCONTRÓ SOLUCIÓN ---")
        print("Motivos posibles:")
        print(f"- El presupuesto de {BUDGET}€ es demasiado bajo.")
        print(f"- Las restricciones (Socket, RAM, Almacenamiento, Perfiles de Presupuesto) son demasiado estrictas.")
        print("- La suma de los porcentajes mínimos de presupuesto supera el 100%.")
        print("- No hay componentes compatibles en los archivos JSON.")