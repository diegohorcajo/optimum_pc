from playwright.sync_api import sync_playwright
import time
import json
from bs4 import BeautifulSoup
import re
from urllib.parse import urljoin
import argparse
import sys
import os

# URLs de filtros completas y corregidas
FILTER_URLS = {
    # Procesadores - por socket
    "procesadores": {
        "socket_am5": "https://www.pccomponentes.com/procesadores/socket-am5",
        "socket_am4": "https://www.pccomponentes.com/procesadores/socket-am4", 
        "socket_1700": "https://www.pccomponentes.com/procesadores/socket-1700",
        "socket_1200": "https://www.pccomponentes.com/procesadores/socket-lga-1200"
    },
    
    # Placas Base - todas las combinaciones socket x tamaño
    "placas-base": {
        "atx_am5": "https://www.pccomponentes.com/placas-base/atx/socket-am5",
        "micro_atx_am5": "https://www.pccomponentes.com/placas-base/micro-atx/socket-am5",
        "mini_itx_am5": "https://www.pccomponentes.com/placas-base/mini-itx/socket-am5",
        "atx_1700": "https://www.pccomponentes.com/placas-base/atx/socket-1700",
        "micro_atx_1700": "https://www.pccomponentes.com/placas-base/micro-atx/socket-1700",
        "mini_itx_1700": "https://www.pccomponentes.com/placas-base/mini-itx/socket-1700",
        "atx_1200": "https://www.pccomponentes.com/placas-base/atx/socket-lga-1200",
        "micro_atx_1200": "https://www.pccomponentes.com/placas-base/micro-atx/socket-lga-1200",
        "mini_itx_1200": "https://www.pccomponentes.com/placas-base/mini-itx/socket-lga-1200",
        "atx_am4": "https://www.pccomponentes.com/placas-base/atx/socket-am4",
        "micro_atx_am4": "https://www.pccomponentes.com/placas-base/micro-atx/socket-am4",
        "mini_itx_am4": "https://www.pccomponentes.com/placas-base/mini-itx/socket-am4"
    },
    
    # Memorias RAM - por tipo
    "memorias-ram": {
        "ddr5": "https://www.pccomponentes.com/memorias-ram/ddr5",
        "ddr4": "https://www.pccomponentes.com/memorias-ram/ddr4"
    },
    
    # Discos Duros - por tipo
    "discos-duros": {
        "ssd": "https://www.pccomponentes.com/discos-duros/disco-ssd",
        "hdd": "https://www.pccomponentes.com/discos-duros/hdd-mecanico",
    },
    
    # Cajas PC - por tamaño
    "cajas-pc": {
        "atx": "https://www.pccomponentes.com/cajas-pc/atx",
        "micro_atx": "https://www.pccomponentes.com/cajas-pc/micro-atx",
        "mini_itx": "https://www.pccomponentes.com/cajas-pc/mini-itx"
    },
    
    # Tarjetas Gráficas - sin filtros, solo parseo
    "tarjetas-graficas": {
        "todas": "https://www.pccomponentes.com/tarjetas-graficas"
    }
}

class EnhancedPCComponentesScraper:
    def __init__(self, headless=True):
        self.headless = headless
        self.base_url = "https://www.pccomponentes.com"
        self.filter_urls = FILTER_URLS
        
    def scrape_hybrid(self, categoria, paginas=2, use_filters=True):
        """Scraping híbrido: filtros + parseo nombre"""
        print(f"🎯 Iniciando scraping híbrido de: {categoria}")
        
        todos_productos = []
        
        if use_filters and categoria in self.filter_urls:
            # Scraping por filtros
            for filtro, url_base in self.filter_urls[categoria].items():
                print(f"\n🔍 Scrapeando filtro: {filtro}")
                productos_filtro = self.scrape_filter_category(url_base, categoria, filtro, paginas)
                todos_productos.extend(productos_filtro)
                
                # Esperar entre filtros
                if filtro != list(self.filter_urls[categoria].keys())[-1]:
                    time.sleep(2)
        else:
            # Fallback a scraping tradicional
            print("⚠️ Usando scraping tradicional (sin filtros)")
            url_base = f"{self.base_url}/{categoria}"
            todos_productos = self.scrape_filter_category(url_base, categoria, "todas", paginas)
        
        # Eliminar duplicados
        productos_unicos = self.eliminar_duplicados(todos_productos)
        print(f"✅ Total productos únicos en {categoria}: {len(productos_unicos)}")
        
        return productos_unicos
    
    def scrape_filter_category(self, url_base, categoria, filtro, paginas):
        """Scraping de una categoría con filtro específico - VERSIÓN MEJORADA"""
        productos = []
        
        for pagina in range(1, paginas + 1):
            if pagina == 1:
                url = url_base
            else:
                url = f"{url_base}?page={pagina}"
            
            print(f"   📖 Página {pagina}: {url}")
            productos_pagina = self.scrape_pagina(url, categoria)
            
            # ENRIQUECER CON DATOS DEL FILTRO (esto es clave)
            datos_filtro = self.enriquecer_con_filtro(categoria, filtro)
            print(f"   🔧 Aplicando filtro: {filtro} -> {datos_filtro}")
            
            for producto in productos_pagina:
                producto.update(datos_filtro)  # ← Esto añade socket/tamaño
                producto.update(self.parsear_nombre(producto['nombre'], categoria))
                producto['filtro_aplicado'] = filtro
            
            productos.extend(productos_pagina)
            
            if pagina < paginas and len(productos_pagina) > 0:
                time.sleep(1.5)
        
        return productos
    
    def scrape_pagina(self, url, categoria):
        """Scrapea una página específica (heredado del código original)"""
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=self.headless)
            context = browser.new_context(
                viewport={'width': 1920, 'height': 1080},
                user_agent='Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'
            )
            
            page = context.new_page()
            productos = []
            
            try:
                page.goto(url, timeout=10000)
                page.wait_for_timeout(3000)
                self.manejar_cookies(page)
                
                page.wait_for_selector('#category-list-product-grid', timeout=2500)
                content = page.content()
                productos = self.extraer_productos_de_html(content, categoria)
                
                return productos
                
            except Exception as e:
                print(f"❌ Error en el scraping: {e}")
                return []
            finally:
                browser.close()
    
    def manejar_cookies(self, page):
        """Maneja el banner de cookies"""
        try:
            cookie_selectors = [
                'button#cookies-accept-all',
                'button[aria-label="Aceptar todas las cookies"]',
                'button:has-text("Aceptar todas")',
            ]
            
            for selector in cookie_selectors:
                try:
                    page.wait_for_selector(selector, timeout=2000)
                    cookie_button = page.query_selector(selector)
                    if cookie_button:
                        cookie_button.click()
                        page.wait_for_timeout(1000)
                        break
                except:
                    continue
        except:
            pass
    
    def extraer_productos_de_html(self, html_content, categoria):
        """Extrae productos del HTML"""
        soup = BeautifulSoup(html_content, 'html.parser')
        productos = []
        
        contenedor_productos = soup.find('div', id='category-list-product-grid')
        if not contenedor_productos:
            return productos
        
        enlaces_productos = contenedor_productos.find_all('a', href=True)
        
        for enlace in enlaces_productos:
            try:
                producto_data = self.extraer_datos_producto(enlace, categoria)
                if producto_data:
                    productos.append(producto_data)
            except Exception as e:
                continue
        
        return productos
    
    def extraer_datos_producto(self, enlace, categoria):
        """Extrae los datos básicos del producto"""
        try:
            nombre = self.extraer_nombre(enlace)
            if not nombre:
                return None
            
            marca = self.extraer_marca(nombre, categoria)
            href = enlace.get('href', '')
            enlace_completo = urljoin(self.base_url, href)
            precio = self.extraer_precio(enlace)
            
            return {
                'categoria': categoria,
                'nombre': nombre,
                'marca': marca,
                'precio': precio,
                'enlace': enlace_completo,
            }
            
        except Exception as e:
            return None
    
    def extraer_nombre(self, enlace):
        """Extrae el nombre del producto"""
        nombre = enlace.get('title', '').strip()
        if nombre:
            return nombre
        
        img = enlace.find('img')
        if img and img.get('alt'):
            return img.get('alt').strip()
        
        texto_enlace = enlace.get_text().strip()
        if texto_enlace and len(texto_enlace) > 10:
            return texto_enlace
        
        return None
    
    def extraer_marca(self, nombre, categoria):
        """Extrae la marca del nombre"""
        marcas_genericas = [
            'AMD', 'INTEL', 'NVIDIA', 'ASUS', 'MSI', 'GIGABYTE', 'ASROCK',
            'CORSAIR', 'KINGSTON', 'CRUCIAL', 'SAMSUNG', 'WD', 'SEAGATE',
            'THERMALTAKE', 'NOCTUA', 'COOLER', 'BE', 'QUIET', 'EVGA', 'ZOTAC',
            'SAPPHIRE', 'XFX', 'PALIT', 'PNY', 'ADATA', 'TEAM', 'GROUP',
            'G.SKILL', 'BIOSTAR', 'COLORFUL', 'LENOVO', 'HP', 'DELL'
        ]
        
        palabras = nombre.upper().split()
        for palabra in palabras:
            if palabra in marcas_genericas:
                return palabra
        
        return palabras[0] if palabras else "DESCONOCIDA"
    
    def extraer_precio(self, enlace):
        """Extrae el precio del producto"""
        try:
            selectores_precio = [
                'div.product-card__price-container span',
                '.c-product-card__price--final',
                '.c-product-card__price',
                '.price-final',
                'span.sale-U4gN9r.priceBase-av5at_',
                'span.styledPrice-roCPNV.priceBase-av5at_',
                'span.priceBase-av5at_',
            ]
                        
            for selector in selectores_precio:
                precio_element = enlace.select_one(selector)
                if precio_element:
                    texto_precio = precio_element.get_text().strip()
                    precio_limpio = self.limpiar_precio(texto_precio)
                    if precio_limpio:
                        return precio_limpio
            
            precio_element = enlace.find(attrs={'data-price': True})
            if precio_element:
                precio_str = precio_element.get('data-price')
                if precio_str:
                    return float(precio_str)
            
            return None
            
        except:
            return None
    
    def limpiar_precio(self, texto_precio):
        """Limpia y convierte el texto del precio a float - VERSIÓN SIMPLIFICADA"""
        try:
            if not texto_precio:
                return None
                
            # Eliminar todo excepto números, comas y puntos
            texto_limpio = re.sub(r'[^\d,.]', '', texto_precio)
            
            if not texto_limpio:
                return None
            
            # Reemplazar todos los puntos (miles) por nada, y comas (decimales) por punto
            if ',' in texto_limpio:
                # Formato europeo: 3.282,95 → quitar puntos y convertir coma a punto
                texto_limpio = texto_limpio.replace('.', '').replace(',', '.')
            else:
                # Formato sin coma: 3282.95 o 3282
                # Si tiene punto y parece ser de miles (más de 2 decimales), eliminarlo
                if '.' in texto_limpio:
                    partes = texto_limpio.split('.')
                    if len(partes) > 1 and len(partes[-1]) > 2:
                        texto_limpio = texto_limpio.replace('.', '')
            
            return float(texto_limpio)
            
        except Exception as e:
            print(f"⚠️ Error limpiando precio '{texto_precio}': {e}")
            return None
        
    def enriquecer_con_filtro(self, categoria, filtro):
        """Añade información basada en el filtro aplicado - VERSIÓN MEJORADA"""
        try:
            if categoria == "procesadores":
                socket = filtro.replace("socket_", "").upper()
                # Normalizar formato
                if socket == "1200":
                    socket = "LGA1200"
                elif socket == "1700":
                    socket = "LGA1700"
                return {"socket": socket}
                
            elif categoria == "placas-base":
                # CORRECCIÓN: Manejar micro_atx, mini_itx correctamente
                if filtro.startswith('micro_atx_'):
                    tamanio = "MICRO_ATX"
                    socket = filtro.replace('micro_atx_', '').upper()
                elif filtro.startswith('mini_itx_'):
                    tamanio = "MINI_ITX" 
                    socket = filtro.replace('mini_itx_', '').upper()
                elif filtro.startswith('atx_'):
                    tamanio = "ATX"
                    socket = filtro.replace('atx_', '').upper()
                else:
                    # Fallback por si acaso
                    partes = filtro.split('_')
                    if len(partes) >= 2:
                        tamanio = partes[0].upper()
                        socket = partes[-1].upper()  # última parte es el socket
                    else:
                        tamanio = "DESCONOCIDO"
                        socket = "DESCONOCIDO"
                
                # ¡FALTABA ESTE RETURN!
                return {
                    "tamanio_placa": tamanio,
                    "socket": socket
                }
                
            elif categoria == "memorias-ram":
                return {"tipo_ram": filtro.upper()}
                
            elif categoria == "discos-duros":
                return {"tipo_disco": filtro.upper()}
                
            elif categoria == "cajas-pc":
                return {"tamanio_max": filtro.upper()}
                
            return {}
            
        except Exception as e:
            print(f"⚠️ Error enriqueciendo con filtro {filtro}: {e}")
            return {}
    
    def parsear_nombre(self, nombre, categoria):
        """Extrae atributos específicos del nombre del producto"""
        try:
            if categoria == "procesadores":
                return self.parsear_procesador(nombre)
            elif categoria == "tarjetas-graficas":
                return self.parsear_grafica(nombre)
            elif categoria == "placas-base":
                return self.parsear_placa_base(nombre)
            elif categoria == "memorias-ram":
                return self.parsear_ram(nombre)
            elif categoria == "discos-duros":
                return self.parsear_disco(nombre)
            elif categoria == "cajas-pc":
                return self.parsear_caja(nombre)
            return {}
        except Exception as e:
            print(f"⚠️ Error parseando nombre: {e}")
            return {}
    
    def parsear_procesador(self, nombre):
        """Extrae atributos de procesadores - VERSIÓN CORREGIDA"""
        atributos = {
            "frecuencia_base_ghz": None,
            "frecuencia_turbo_ghz": None, 
            "nucleos_estimados": None,
        }
        
        try:
            # Frecuencia - patrones mejorados según la regla
            freq_patterns = [
                # Formato: 3.8/5.3 GHz (con espacio)
                r'(\d+\.?\d*)\s*\/\s*(\d+\.?\d*)\s*GHz',
                # Formato: 3.8/5.3GHz (sin espacio)
                r'(\d+\.?\d*)\/(\d+\.?\d*)GHz',
                # Formato: 4.2 GHz/5 GHz (con espacios)
                r'(\d+\.?\d*)\s*GHz\s*\/\s*(\d+\.?\d*)\s*GHz',
                # Formato solo un número: 3.8 GHz
                r'(\d+\.?\d*)\s*GHz',
                # Formato solo un número sin espacio: 3.8GHz
                r'(\d+\.?\d*)GHz',
            ]
            
            frecuencia_encontrada = False
            
            for pattern in freq_patterns:
                freq_match = re.search(pattern, nombre, re.IGNORECASE)
                if freq_match:
                    if freq_match.lastindex == 2:  # Tiene dos grupos (base/turbo)
                        atributos["frecuencia_base_ghz"] = float(freq_match.group(1))
                        atributos["frecuencia_turbo_ghz"] = float(freq_match.group(2))
                    else:  # Solo un grupo (solo base)
                        atributos["frecuencia_base_ghz"] = float(freq_match.group(1))
                        atributos["frecuencia_turbo_ghz"] = None
                    frecuencia_encontrada = True
                    break
            
            # Si no encontramos frecuencia con los patrones GHz, buscar alternativas
            if not frecuencia_encontrada:
                # Buscar patrones alternativos como "4.2Ghz" o "3.6 GHz"
                alt_patterns = [
                    r'(\d+\.?\d*)\s*Ghz',
                    r'(\d+\.?\d*)Ghz',
                    r'(\d+\.?\d*)\s*GHZ',
                    r'(\d+\.?\d*)GHZ',
                ]
                
                for pattern in alt_patterns:
                    alt_match = re.search(pattern, nombre, re.IGNORECASE)
                    if alt_match:
                        atributos["frecuencia_base_ghz"] = float(alt_match.group(1))
                        atributos["frecuencia_turbo_ghz"] = None
                        break
            
            # Núcleos estimados
            if 'RYZEN 9' in nombre.upper() or 'CORE I9' in nombre.upper():
                atributos["nucleos_estimados"] = 12
            elif 'RYZEN 7' in nombre.upper() or 'CORE I7' in nombre.upper():
                atributos["nucleos_estimados"] = 8
            elif 'RYZEN 5' in nombre.upper() or 'CORE I5' in nombre.upper():
                atributos["nucleos_estimados"] = 6
            elif 'RYZEN 3' in nombre.upper() or 'CORE I3' in nombre.upper():
                atributos["nucleos_estimados"] = 4
            elif 'CELERON' in nombre.upper() or 'PENTIUM' in nombre.upper():
                atributos["nucleos_estimados"] = 2
                
            # Socket detectado (como respaldo)
            socket_patterns = [
                r'AM[45]', r'SOCKET\s*AM[45]', r'1700', r'1200', r'LGA\s*1700', r'LGA\s*1200'
            ]
            for pattern in socket_patterns:
                socket_match = re.search(pattern, nombre, re.IGNORECASE)
                if socket_match:
                    socket_val = socket_match.group(0).upper()
                    # Normalizar formato
                    if 'AM4' in socket_val or 'AM5' in socket_val:
                        atributos["socket_detectado"] = socket_val.replace('SOCKET', '').strip()
                    elif '1700' in socket_val:
                        atributos["socket_detectado"] = "1700"
                    elif '1200' in socket_val:
                        atributos["socket_detectado"] = "1200"
                    break
                    
        except Exception as e:
            print(f"⚠️ Error parseando procesador '{nombre}': {e}")
        
        return atributos
    
    def parsear_grafica(self, nombre):
        """Extrae atributos de tarjetas gráficas - VERSIÓN MEJORADA"""
        atributos = {
            "vram_gb": None,
            "tipo_memoria": None,
            "modelo_gpu": None,
            "dlss": False,
            "fsr": False,
            "ray_tracing": False
        }
        
        try:
            # VRAM - patrones más flexibles
            vram_patterns = [
                r'(\d+)\s*GB\s*GDDR[3-7X]',
                r'(\d+)\s*GB\s*DDR[3-6]',
                r'(\d+)\s*GB',
                r'(\d+)GB'
            ]
            
            for pattern in vram_patterns:
                vram_match = re.search(pattern, nombre, re.IGNORECASE)
                if vram_match:
                    atributos["vram_gb"] = int(vram_match.group(1))
                    break
            
            # Tipo memoria
            memoria_patterns = [
                (r'GDDR7', "GDDR7"),
                (r'GDDR6X', "GDDR6X"),
                (r'GDDR6', "GDDR6"), 
                (r'GDDR5', "GDDR5"),
                (r'DDR5', "DDR5"),
                (r'DDR4', "DDR4")
            ]
            
            for pattern, tipo in memoria_patterns:
                if re.search(pattern, nombre, re.IGNORECASE):
                    atributos["tipo_memoria"] = tipo
                    break
            
            # Tecnologías (booleanas)
            atributos["dlss"] = 'DLSS' in nombre.upper()
            atributos["fsr"] = 'FSR' in nombre.upper()
            atributos["ray_tracing"] = 'RAY TRACING' in nombre.upper() or 'RTX' in nombre
            
            # Modelo GPU
            modelo_patterns = [
                r'(RTX\s*\d+\s*\w*)',
                r'(GTX\s*\d+\s*\w*)', 
                r'(RX\s*\d+\s*\w*)',
                r'(RADEON\s*RX\s*\d+\s*\w*)'
            ]
            
            for pattern in modelo_patterns:
                modelo_match = re.search(pattern, nombre, re.IGNORECASE)
                if modelo_match:
                    atributos["modelo_gpu"] = modelo_match.group(0).strip()
                    break
                    
        except Exception as e:
            print(f"⚠️ Error parseando gráfica '{nombre}': {e}")
        
        return atributos
    

    def parsear_placa_base(self, nombre):
        """Extrae atributos de placas base - VERSIÓN MEJORADA"""
        atributos = {
            "chipset": None,
            "wifi": False,
            "bluetooth": False,
            "rgb": False
        }
        
        try:
            # Chipset
            chipset_match = re.search(r'([ABXZ]\d+|H\d+|B\d+|X\d+|Z\d+)', nombre)
            if chipset_match:
                atributos["chipset"] = chipset_match.group(0)
            
            # Características
            atributos["wifi"] = 'WIFI' in nombre.upper()
            atributos["bluetooth"] = 'BLUETOOTH' in nombre.upper() or 'BT' in nombre.upper()
            atributos["rgb"] = 'RGB' in nombre.upper()
            
        except Exception as e:
            print(f"⚠️ Error parseando placa base '{nombre}': {e}")
        
        return atributos
    

    def parsear_ram(self, nombre):
        """Extrae atributos de memoria RAM - VERSIÓN MEJORADA"""
        atributos = {
            "capacidad_gb": None,
            "velocidad_mhz": None,
            "latencia_cl": None,
            "rgb": False
        }
        
        try:
            # Capacidad
            capacidad_match = re.search(r'(\d+)\s*GB', nombre, re.IGNORECASE)
            if capacidad_match:
                atributos["capacidad_gb"] = int(capacidad_match.group(1))
            
            # Velocidad
            velocidad_match = re.search(r'(\d+)\s*MHz', nombre, re.IGNORECASE)
            if velocidad_match:
                atributos["velocidad_mhz"] = int(velocidad_match.group(1))
            
            # Latencia
            latencia_match = re.search(r'CL(\d+)', nombre, re.IGNORECASE)
            if latencia_match:
                atributos["latencia_cl"] = int(latencia_match.group(1))
            
            # RGB
            atributos["rgb"] = 'RGB' in nombre.upper()
            
        except Exception as e:
            print(f"⚠️ Error parseando RAM '{nombre}': {e}")
        
        return atributos
    
    def parsear_disco(self, nombre):
        """Extrae atributos de discos duros - VERSIÓN MEJORADA"""
        atributos = {
            "capacidad_tb": None,
            "capacidad_gb": None, 
            "velocidad_mbs": None,
            "interfaz": None,
            "tipo_almacenamiento": None
        }
        
        try:
            # CAPACIDAD - manejar GB, TB, Gb, Tb, etc.
            capacidad_match = re.search(r'(\d+)\s*(GB|TB|Gb|Tb)', nombre, re.IGNORECASE)
            if capacidad_match:
                valor = int(capacidad_match.group(1))
                unidad = capacidad_match.group(2).upper()
                
                if unidad in ['GB', 'GB']:
                    atributos["capacidad_gb"] = valor
                    atributos["capacidad_tb"] = round(valor / 1024, 2)  # Conversión a TB
                elif unidad in ['TB', 'TB']:
                    atributos["capacidad_tb"] = valor
                    atributos["capacidad_gb"] = valor * 1024  # Conversión a GB
            
            # VELOCIDAD - más patrones flexibles
            velocidad_patterns = [
                r'(\d+)\s*MB/s',      # 555MB/s
                r'(\d+)\s*MB\/s',     # 555MB/s (con escape)
                r'(\d+)\s*MB\s*\/\s*s', # 555 MB / s
                r'(\d+)\s*MBPS',      # 555MBPS
                r'(\d+)\s*MB',        # 555MB (como fallback)
            ]
            
            for pattern in velocidad_patterns:
                velocidad_match = re.search(pattern, nombre, re.IGNORECASE)
                if velocidad_match:
                    atributos["velocidad_mbs"] = int(velocidad_match.group(1))
                    break
            
            # INTERFAZ
            if 'NVME' in nombre.upper() or 'M.2' in nombre.upper():
                atributos["interfaz"] = "NVMe"
            elif 'SATA' in nombre.upper() or 'SATA3' in nombre.upper():
                atributos["interfaz"] = "SATA"
            elif 'USB' in nombre.upper():
                atributos["interfaz"] = "USB"
            elif 'PCIe' in nombre.upper() or 'PCI-E' in nombre.upper():
                atributos["interfaz"] = "PCIe"
            
            # TIPO ALMACENAMIENTO
            if 'SSD' in nombre.upper():
                atributos["tipo_almacenamiento"] = "SSD"
            elif 'HDD' in nombre.upper() or 'MECANICO' in nombre.upper():
                atributos["tipo_almacenamiento"] = "HDD"
            elif 'NVME' in nombre.upper():
                atributos["tipo_almacenamiento"] = "NVMe"
                
        except Exception as e:
            print(f"⚠️ Error parseando disco '{nombre}': {e}")
        
        return atributos
    

    def parsear_caja(self, nombre):
        """Extrae atributos de cajas PC - VERSIÓN MEJORADA"""
        atributos = {
            "ventiladores_incluidos": None,
            "rgb": False,
            "cristal_templado": False,
            "usb": False
        }
        
        try:
            # Ventiladores
            fans_match = re.search(r'(\d+)x?\s*[Ff]an', nombre)
            if fans_match:
                atributos["ventiladores_incluidos"] = int(fans_match.group(1))
            
            # Características
            atributos["rgb"] = 'RGB' in nombre.upper()
            atributos["cristal_templado"] = 'CRISTAL' in nombre.upper() or 'VIDRIO' in nombre.upper()
            atributos["usb"] = 'USB' in nombre.upper()
            
        except Exception as e:
            print(f"⚠️ Error parseando caja '{nombre}': {e}")
        
        return atributos
    

    def eliminar_duplicados(self, productos):
        """Elimina productos duplicados basándose en la URL"""
        seen = set()
        productos_unicos = []
        
        for producto in productos:
            if producto['enlace'] not in seen:
                seen.add(producto['enlace'])
                productos_unicos.append(producto)
        
        return productos_unicos

# Funciones de utilidad actualizadas
def scrape_multiple_categorias_enhanced(categorias, paginas_por_categoria=2, headless=True, use_filters=True):
    """Scrapea múltiples categorías con el sistema mejorado"""
    scraper = EnhancedPCComponentesScraper(headless=headless)
    todos_productos = {}
    
    for categoria in categorias:
        print(f"\n{'='*60}")
        print(f"🔄 Procesando categoría: {categoria}")
        print(f"{'='*60}")
        
        productos = scraper.scrape_hybrid(categoria, paginas=paginas_por_categoria, use_filters=use_filters)
        todos_productos[categoria] = productos
        
        # Estadísticas de la categoría
        productos_con_precio = [p for p in productos if p['precio'] is not None]
        print(f"📊 {categoria}: {len(productos)} productos, {len(productos_con_precio)} con precio")
        
        if categoria != categorias[-1]:
            time.sleep(3)
    
    return todos_productos

def guardar_datos_mejorados(productos_por_categoria, archivo_base='pccomponentes'):
    """Guarda los datos enriquecidos"""
    os.makedirs('data', exist_ok=True)
    
    # Guardar datos completos
    archivo_completo = f'data/{archivo_base}_completo.json'
    with open(archivo_completo, 'w', encoding='utf-8') as f:
        json.dump(productos_por_categoria, f, ensure_ascii=False, indent=2)
    print(f"💾 Datos completos guardados en {archivo_completo}")
    
    # Guardar por categorías separadas
    for categoria, productos in productos_por_categoria.items():
        archivo_categoria = f'data/{archivo_base}_{categoria}.json'
        with open(archivo_categoria, 'w', encoding='utf-8') as f:
            json.dump(productos, f, ensure_ascii=False, indent=2)
        print(f"💾 {categoria}: {len(productos)} productos guardados")

def mostrar_estadisticas_mejoradas(productos_por_categoria):
    """Muestra estadísticas detalladas"""
    print(f"\n{'='*70}")
    print("📊 ESTADÍSTICAS MEJORADAS - DATOS ENRIQUECIDOS")
    print(f"{'='*70}")
    
    total_productos = 0
    total_con_precio = 0
    
    for categoria, productos in productos_por_categoria.items():
        productos_con_precio = [p for p in productos if p['precio'] is not None]
        
        print(f"\n📁 {categoria.upper()}:")
        print(f"   Productos totales: {len(productos)}")
        print(f"   Con precio: {len(productos_con_precio)}")
        
        # Estadísticas específicas por categoría
        if categoria == "procesadores":
            con_frecuencia = [p for p in productos if 'frecuencia_base_ghz' in p or 'frecuencia_ghz' in p]
            print(f"   Con frecuencia: {len(con_frecuencia)}")
        
        elif categoria == "tarjetas-graficas":
            con_vram = [p for p in productos if 'vram_gb' in p]
            print(f"   Con VRAM detectada: {len(con_vram)}")
        
        elif categoria == "placas-base":
            con_chipset = [p for p in productos if 'chipset' in p]
            print(f"   Con chipset detectado: {len(con_chipset)}")
        
        if productos_con_precio:
            precios = [p['precio'] for p in productos_con_precio]
            print(f"   Precio mínimo: {min(precios):.2f}€")
            print(f"   Precio máximo: {max(precios):.2f}€")
            print(f"   Precio promedio: {sum(precios)/len(precios):.2f}€")
        
        total_productos += len(productos)
        total_con_precio += len(productos_con_precio)
    
    print(f"\n📈 TOTALES:")
    print(f"   Categorías procesadas: {len(productos_por_categoria)}")
    print(f"   Productos totales: {total_productos}")
    print(f"   Productos con precio: {total_con_precio}")

def mostrar_ejemplos_enriquecidos(productos_por_categoria, ejemplos_por_categoria=2):
    """Muestra ejemplos con datos enriquecidos"""
    print(f"\n{'='*60}")
    print("🎯 EJEMPLOS ENRIQUECIDOS POR CATEGORÍA")
    print(f"{'='*60}")
    
    for categoria, productos in productos_por_categoria.items():
        if productos:
            print(f"\n📋 {categoria.upper()} (mostrando {ejemplos_por_categoria} ejemplos):")
            for i, producto in enumerate(productos[:ejemplos_por_categoria]):
                precio = f"{producto['precio']}€" if producto['precio'] else "No disponible"
                print(f"   {i+1}. {producto['nombre']}")
                print(f"      Marca: {producto['marca']} | Precio: {precio}")
                
                # Mostrar atributos enriquecidos
                atributos_extra = [k for k in producto.keys() if k not in ['categoria', 'nombre', 'marca', 'precio', 'enlace', 'url_completa']]
                if atributos_extra:
                    print(f"      Atributos: {', '.join(atributos_extra)}")

# Configuración de argumentos actualizada
def configurar_argumentos():
    parser = argparse.ArgumentParser(description='Scraper Mejorado de PC Componentes')
    
    # Argumentos individuales para cada categoría
    parser.add_argument('--procesadores', action='store_true', help='Scrapear procesadores')
    parser.add_argument('--tarjetas-graficas', action='store_true', help='Scrapear tarjetas gráficas')
    parser.add_argument('--placas-base', action='store_true', help='Scrapear placas base')
    parser.add_argument('--discos-duros', action='store_true', help='Scrapear discos duros')
    parser.add_argument('--memorias-ram', action='store_true', help='Scrapear memorias RAM')
    parser.add_argument('--cajas-pc', action='store_true', help='Scrapear cajas de ordenador')
    
    # Argumentos generales
    parser.add_argument('--todas', action='store_true', help='Scrapear todas las categorías')
    parser.add_argument('--paginas', type=int, default=2, help='Número de páginas por categoría (default: 2)')
    parser.add_argument('--visible', action='store_true', help='Ejecutar con navegador visible')
    parser.add_argument('--sin-filtros', action='store_true', help='No usar filtros (scraping tradicional)')
    parser.add_argument('--output', type=str, default='pccomponentes', help='Nombre base para archivos de salida')
    
    return parser.parse_args()

def obtener_categorias_seleccionadas(args):
    categorias_disponibles = {
        'procesadores': args.procesadores,
        'tarjetas-graficas': args.tarjetas_graficas,
        'placas-base': args.placas_base,
        'discos-duros': args.discos_duros,
        'memorias-ram': args.memorias_ram,
        'cajas-pc': args.cajas_pc
    }
    
    if args.todas:
        return list(categorias_disponibles.keys())
    
    categorias_seleccionadas = [cat for cat, seleccionado in categorias_disponibles.items() if seleccionado]
    
    if not categorias_seleccionadas:
        print("❌ No se seleccionaron categorías. Usa --help para ver las opciones.")
        print("   Ejemplo: python scrapper_mejorado.py --procesadores --tarjetas-graficas")
        print("   O usa --todas para scrapear todas las categorías")
        sys.exit(1)
    
    return categorias_seleccionadas

def main():
    """Función principal del scraper mejorado"""
    args = configurar_argumentos()
    
    categorias = obtener_categorias_seleccionadas(args)
    
    print("🚀 INICIANDO SCRAPER MEJORADO DE PC COMPONENTES")
    print(f"📂 Categorías: {', '.join(categorias)}")
    print(f"📄 Páginas por categoría: {args.paginas}")
    print(f"🎯 Filtros: {'Desactivados' if args.sin_filtros else 'Activados'}")
    print(f"👀 Navegador: {'Visible' if args.visible else 'Headless'}")
    
    # Scrapear con el sistema mejorado
    productos_por_categoria = scrape_multiple_categorias_enhanced(
        categorias=categorias,
        paginas_por_categoria=args.paginas,
        headless=not args.visible,
        use_filters=not args.sin_filtros
    )
    
    # Guardar resultados
    guardar_datos_mejorados(productos_por_categoria, archivo_base=args.output)
    
    # Mostrar estadísticas
    mostrar_estadisticas_mejoradas(productos_por_categoria)
    
    # Mostrar ejemplos
    mostrar_ejemplos_enriquecidos(productos_por_categoria)
    
    print(f"\n✅ SCRAPING MEJORADO COMPLETADO!")
    print(f"   Categorías: {len(categorias)}")
    print(f"   Productos totales: {sum(len(prods) for prods in productos_por_categoria.values())}")

if __name__ == "__main__":
    main()