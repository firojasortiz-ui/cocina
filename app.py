"""Evaluación N°3 | Programación Avanzada | I CRIM Sistemas de Armas
Academia Politécnica Militar | 26-11-2026 | Profesor: Dr. Carlos Santibáñez Rodríguez
Alumno: CAP FELIPE ROJAS ORTIZ 
Librerías: streamlit, supabase, pandas, plotly
Sistema de preparación de menús, envases indivisibles y mermas."""
import streamlit as st
import pandas as pd
import plotly.express as px
import hmac
from math import ceil
from supabase import create_client


# USUARIOS
def rol():
    return st.session_state.get('rol')

def exigir(*roles):
    if rol() not in roles:
        raise PermissionError('Acceso no autorizado')

def acceso():
    if rol() not in ('cocina', 'administrador'):
        with st.form('login'):
            usuario = st.text_input('Usuario')
            clave = st.text_input('Contraseña', type='password')
            entrar = st.form_submit_button('Ingresar')
        if entrar:
            for perfil in ('cocina', 'administrador'):
                configuracion = st.secrets['usuarios'][perfil]
                if usuario == configuracion['usuario'] and hmac.compare_digest(clave.encode(), configuracion['clave'].encode()):
                    if len(clave) < 12 or clave.startswith('CAMBIAR'):
                        st.error('Configure una contraseña propia de al menos 12 caracteres.')
                        st.stop()
                    st.session_state['rol'] = perfil
                    st.session_state['usuario'] = usuario
                    st.rerun()
            st.error('Credenciales incorrectas')
        st.stop()
    with st.sidebar:
        st.write(f'Perfil: **{rol()}**')
        if st.button('Cerrar sesión'):
            st.session_state.clear()
            st.rerun()

# CALCULOS
def calcular_insumo(comensales: int, cantidad_base: float, capacidad_envase: float, costo_envase: float) -> dict:
    """cantidad_base es el consumo requerido para cuatro comensales, en unidades normalizadas."""
    if comensales <= 0 or cantidad_base <= 0 or capacidad_envase <= 0 or costo_envase < 0:
        raise ValueError("Los comensales y cantidades deben ser positivos; el costo no puede ser negativo")
    requerido = cantidad_base * comensales / 4
    envases = ceil(round(requerido / capacidad_envase, 10))
    sobrante = max(0.0, envases * capacidad_envase - requerido)
    return {
        "requerido": round(requerido, 4), "envases": envases,
        "sobrante": round(sobrante, 4),
        "costo": round(envases * costo_envase, 2),
        "perdida_merma": round(sobrante / capacidad_envase * costo_envase, 2),
    }

def totales(detalles: list[dict], comensales: int, margen_comercial=False) -> dict:
    if comensales <= 0:
        raise ValueError("Comensales debe ser positivo")
    costo = sum(d["costo"] for d in detalles)
    merma = sum(d["perdida_merma"] for d in detalles)
    unitario = costo / comensales
    precio = round(unitario / 0.75 if margen_comercial else unitario * 1.25, 2)
    return {"costo_total": round(costo, 2), "perdida_merma": round(merma, 2),
            "costo_plato": round(unitario, 2), "precio_plato": precio,
            "venta_proyectada": round(precio * comensales, 2)}

def busqueda_secuencial(registros, identificador):
    for registro in registros:
        if registro.get("id") == identificador:
            return registro
    return None

def ordenamiento_insercion(registros, clave="perdida_merma", descendente=True):
    """Ordenamiento interno explícito para cumplir contenido de algoritmos."""
    salida = list(registros)
    for i in range(1, len(salida)):
        actual = salida[i]
        j = i - 1
        while j >= 0 and ((salida[j].get(clave, 0) < actual.get(clave, 0)) if descendente else (salida[j].get(clave, 0) > actual.get(clave, 0))):
            salida[j + 1] = salida[j]
            j -= 1
        salida[j + 1] = actual
    return salida

# DATABASE
@st.cache_resource
def client():
    # Admite credenciales en la raíz o dentro de [SUPABASE].
    config = st.secrets.get("SUPABASE", st.secrets)
    url = str(config.get("SUPABASE_URL", "")).strip().rstrip("/")
    key = str(config.get("SUPABASE_SERVER_KEY", config.get("SUPABASE_SECRET_KEY", ""))).strip()
    if not url.startswith("https://") or not key:
        raise ValueError("Configure SUPABASE_URL y SUPABASE_SERVER_KEY en secrets.toml")
    if key.startswith("sb_publishable_"):
        raise ValueError("Utilice una clave secreta de servidor, no publishable.")
    return create_client(url, key)

def mostrar_error(exc):
    # No mostrar trazas ni credenciales en la interfaz.
    mensaje = str(exc)
    try:
        config = st.secrets.get("SUPABASE", st.secrets)
        for nombre in ("SUPABASE_SERVER_KEY", "SUPABASE_SECRET_KEY"):
            secreto = str(config.get(nombre, ""))
            if secreto:
                mensaje = mensaje.replace(secreto, "[OCULTO]")
    except Exception:
        pass
    st.error(f"{type(exc).__name__}: {mensaje}")


def leer(tabla):
    filas = []
    while True:
        lote = client().table(tabla).select('*').order('orden_id' if tabla == 'orden_finanzas' else 'id').range(len(filas), len(filas)+499).execute().data
        filas.extend(lote)
        if len(lote) < 500:
            return filas

def recetas():
    exigir('cocina','administrador')
    return client().table('recetas').select('id,nombre').order('nombre').execute().data

def crear_orden(receta_id, comensales, margen_comercial=False):
    exigir('cocina','administrador')
    if not isinstance(comensales, int) or comensales <= 0:
        raise ValueError('Cantidad inválida')
    receta = client().table('recetas').select('*').eq('id', receta_id).single().execute().data
    items = client().table('receta_ingredientes').select('cantidad_base,ingredientes(*)').eq('receta_id',receta_id).execute().data
    if not items:
        raise ValueError('Receta sin ingredientes')
    detalles, preparacion, analisis = [], [], []
    for item in items:
        i = item['ingredientes']
        d = calcular_insumo(comensales, float(item['cantidad_base'])*4/receta['comensales_base'], float(i['capacidad_envase']), float(i['costo_envase']))
        detalles.append(dict(d, ingrediente_id=i['id']))
        preparacion.append({'Ingrediente':i['nombre'],'Envases/unidades completas':d['envases'],'Presentación':i['presentacion']})
        adquirido = d['envases'] * float(i['capacidad_envase'])
        analisis.append({'Ingrediente': i['nombre'], 'Unidad': i['unidad_consumo'],
                         'Requerido': d['requerido'], 'Envases': d['envases'],
                         'Adquirido': adquirido, 'Sobrante': d['sobrante'],
                         'Merma (%)': round(100*d['sobrante']/adquirido, 2),
                         'Costo total ($)': d['costo'], 'Merma total ($)': d['perdida_merma'],
                         'Merma por plato ($)': round(d['perdida_merma']/comensales, 2),
                         'Costo por plato ($)': round(d['costo']/comensales, 2)})
    finanzas = totales(detalles,comensales,margen_comercial)
    orden = client().table('ordenes').insert({'receta_id':receta_id,'comensales':comensales,'creado_por':st.session_state['usuario']}).execute().data[0]['id']
    try:
        client().table('orden_detalles').insert([dict(d,orden_id=orden) for d in detalles]).execute()
        client().table('orden_finanzas').insert(dict(finanzas,orden_id=orden)).execute()
    except Exception:
        client().table('ordenes').delete().eq('id',orden).execute()
        raise
    return {'orden_id':orden,'preparacion':preparacion,'analisis':analisis,'finanzas':finanzas,'comensales':comensales}

def historial():
    exigir('administrador')
    nombres = {r['id']:r['nombre'] for r in leer('recetas')}
    finanzas = {r['orden_id']:r for r in leer('orden_finanzas')}
    return sorted([dict(o,menu=nombres[o['receta_id']],**{k:v for k,v in finanzas[o['id']].items() if k!='orden_id'}) for o in leer('ordenes') if o['id'] in finanzas],key=lambda o:o['fecha'],reverse=True)

def mermas():
    exigir('administrador')
    nombres = {r['id']:r['nombre'] for r in leer('ingredientes')}
    validas = {r['orden_id'] for r in leer('orden_finanzas')}
    return [dict(d,ingrediente=nombres[d['ingrediente_id']]) for d in leer('orden_detalles') if d['orden_id'] in validas]

# COCINA
def mostrar_cocina():
    st.subheader("Nueva orden de preparación")
    menus = recetas()
    if not menus:
        st.warning("No hay recetas cargadas. Ejecute database.sql primero.")
        return
    opciones = {r["nombre"]: r["id"] for r in menus}
    with st.form("orden"):
        nombre = st.selectbox("Seleccione menú", list(opciones))
        comensales = st.number_input("Cantidad de comensales", min_value=1, value=4, step=1)
        margen = False
        if rol() == 'administrador':
            margen = st.radio('Método de ganancia', ['Recargo del 25% sobre costo', 'Margen comercial del 25% sobre venta']) == 'Margen comercial del 25% sobre venta'
        enviar = st.form_submit_button("Registrar servicio y generar orden")
    if enviar:
        try:
            resultado = crear_orden(opciones[nombre], int(comensales), margen)
            st.success("Servicio guardado en Supabase")
            st.subheader("Orden para cocina")
            filas = resultado.get("preparacion", [])
            st.dataframe(pd.DataFrame(filas), use_container_width=True, hide_index=True)
            st.caption("Se muestran únicamente ingredientes y cantidades de envases completos.")
            if rol() == 'administrador':
                mostrar_finanzas_orden(resultado['finanzas'], resultado['comensales'])
                st.dataframe(pd.DataFrame(resultado['analisis']), hide_index=True, use_container_width=True)
        except Exception as exc:
            mostrar_error(exc)

# ADMINISTRADOR
def dinero(valor):
    return '$' + f'{float(valor):,.2f}'.replace(',', '_').replace('.', ',').replace('_', '.')

def mostrar_finanzas_orden(f, n):
    exigir('administrador')
    st.subheader('Análisis económico de la orden')
    costo, merma, venta = map(float, (f['costo_total'], f['perdida_merma'], f['venta_proyectada']))
    a,b,c,d = st.columns(4)
    a.metric('Platos preparados', n)
    b.metric('Costo total envases', dinero(costo))
    c.metric('Costo real por plato', dinero(costo/n))
    d.metric('Precio venta por plato', dinero(f['precio_plato']))
    a,b,c,d = st.columns(4)
    a.metric('Merma total', dinero(merma))
    b.metric('Merma por plato', dinero(merma/n))
    c.metric('Venta total proyectada', dinero(venta))
    d.metric('Ganancia proyectada', dinero(venta-costo))
    st.caption('La merma es el valor del sobrante no aprovechado; ya está incluida en el costo total. No se suma dos veces. Se supone un plato por comensal y venta de todos los platos.')

def mostrar_administrador():
    exigir("administrador")
    st.divider()
    st.subheader("Panel gerencial")
    registros = historial()
    if registros:
        df = pd.DataFrame(registros)
        for campo in ['costo_total','perdida_merma','venta_proyectada','precio_plato','costo_plato','comensales']:
            df[campo] = pd.to_numeric(df[campo])
        df['merma_por_plato'] = (df['perdida_merma']/df['comensales']).round(2)
        df['ganancia_total'] = (df['venta_proyectada']-df['costo_total']).round(2)
        st.metric('Total platos preparados', int(df['comensales'].sum()))
        st.metric('Merma promedio por plato', dinero(df['perdida_merma'].sum()/df['comensales'].sum()))
        seleccion = st.selectbox('Consultar detalle de orden', registros, format_func=lambda o: f"Orden {o['id']} | {o['menu']} | {o['comensales']} platos")
        mostrar_finanzas_orden(seleccion, int(seleccion['comensales']))
        detalle = client().table('orden_detalles').select('*').eq('orden_id',seleccion['id']).execute().data
        ingredientes = {i['id']:i for i in leer('ingredientes')}
        filas = []
        for d in detalle:
            i = ingredientes[d['ingrediente_id']]
            adquirido = float(d['requerido']) + float(d['sobrante'])
            filas.append({'Ingrediente':i['nombre'],'Unidad':i['unidad_consumo'],'Envases':d['envases'], 'Requerido':d['requerido'],'Adquirido':adquirido,'Sobrante':d['sobrante'],'Merma (%)':round(100*float(d['sobrante'])/adquirido,2) if adquirido else 0,'Costo total ($)':d['costo'],'Merma total ($)':d['perdida_merma'],'Merma por plato ($)':round(float(d['perdida_merma'])/seleccion['comensales'],2),'Costo por plato ($)':round(float(d['costo'])/seleccion['comensales'],2)})
        st.dataframe(pd.DataFrame(filas), hide_index=True, use_container_width=True)
        c1, c2, c3, c4 = st.columns(4)
        c1.metric("Servicios", len(df))
        c2.metric("Costo total", f"${df['costo_total'].sum():,.0f}")
        c3.metric("Pérdida por merma", f"${df['perdida_merma'].sum():,.0f}")
        c4.metric("Ventas proyectadas", f"${df['venta_proyectada'].sum():,.0f}")
        filtro = st.selectbox("Filtrar menú", ["Todos"] + sorted(df["menu"].unique().tolist()))
        vista = df if filtro == "Todos" else df[df["menu"] == filtro]
        st.dataframe(vista, use_container_width=True, hide_index=True)
        st.download_button("Exportar historial CSV (ordenamiento externo)", vista.to_csv(index=False).encode("utf-8-sig"), "historial_nov26.csv", "text/csv")
        perdidas = pd.DataFrame(mermas())
        if not perdidas.empty:
            st.subheader("Pérdidas por ingrediente")
            agrupado = perdidas.groupby("ingrediente", as_index=False)["perdida_merma"].sum()
            ordenado = ordenamiento_insercion(agrupado.to_dict("records"))
            st.plotly_chart(px.bar(pd.DataFrame(ordenado), x="ingrediente", y="perdida_merma", title="Merma económica acumulada"), use_container_width=True)
            st.dataframe(pd.DataFrame(ordenado), hide_index=True)
            with st.expander("Ejemplo de búsqueda secuencial"):
                st.write("Primer registro encontrado:", busqueda_secuencial(registros, registros[0]["id"]))
    else:
        st.info("Todavía no hay servicios registrados.")

# APLICACIÓN PRINCIPAL
def main():
    st.set_page_config(page_title="NOV26 | Control de cocina", page_icon="🍽️", layout="wide")
    st.title("🍽️ Control de cocina e inventario")
    st.caption("Evaluación 03 · Programación Avanzada · 26 de noviembre de 2026")
    try:
        acceso()
        respuesta = client().table("recetas").select("id").execute()
        st.sidebar.success(f"Supabase conectado: {len(respuesta.data)} recetas")
        mostrar_cocina()
        if rol() == "administrador":
            mostrar_administrador()
    except Exception as e:
        mostrar_error(e)


if __name__ == "__main__":
    main()
