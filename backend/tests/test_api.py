from datetime import datetime

import pytest

from app import services


def auth(client, username, password):
    token = client.post("/api/auth/login", data={"username": username, "password": password}).json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def base(client, admin_headers):
    """Área, rol, horario activo y un empleado listo para timbrar."""
    area = client.post("/api/areas", json={"nombre": "Inspección", "iniciales": "DAI"}, headers=admin_headers).json()
    rol = client.post("/api/roles", json={"role_name": "Gestor técnico de expediente"}, headers=admin_headers).json()
    client.post("/api/horarios", json={
        "hora_ingreso": "08:00", "almuerzo": "13:00", "regreso_almuerzo": "14:00",
        "salida": "17:00", "minutos_almuerzo": 30, "is_active": True,
    }, headers=admin_headers)
    res = client.post("/api/users", json={
        "nombres": "Ana", "apellidos": "Mora", "email": "ana@sae.gob.ec", "username": "ana",
        "password": "secreta123", "id_area": area["id"], "id_rol": rol["id"],
    }, headers=admin_headers)
    assert res.status_code == 201, res.text
    return {"area": area, "rol": rol, "emp": auth(client, "ana", "secreta123")}


def timbrar_a(client, monkeypatch, headers, hhmm, lugar="oficina"):
    h, m = map(int, hhmm.split(":"))
    monkeypatch.setattr(services, "ahora_local", lambda: datetime(2026, 12, 9, h, m))
    return client.post("/api/biometrico/timbrar", json={"lugar": lugar}, headers=headers)


def test_login_y_token(client):
    assert client.post("/api/auth/login", data={"username": "admin", "password": "mala"}).status_code == 401
    assert client.get("/api/areas").status_code == 401


def test_catalogos_crud_y_permisos(client, admin_headers, base):
    # Duplicado de iniciales, sin importar mayúsculas
    dup = client.post("/api/areas", json={"nombre": "Otra", "iniciales": "dai"}, headers=admin_headers)
    assert dup.status_code == 409

    area_id = base["area"]["id"]
    res = client.put(f"/api/areas/{area_id}", json={"nombre": "Inspección", "iniciales": "DAI", "is_active": False}, headers=admin_headers)
    assert res.json()["is_active"] is False

    # El empleado ve los catálogos pero no los modifica
    assert client.get("/api/roles", headers=base["emp"]).status_code == 200
    assert client.post("/api/roles", json={"role_name": "Director de área"}, headers=base["emp"]).status_code == 403
    assert client.get("/api/users", headers=base["emp"]).status_code == 403


def test_empleado_con_area_inactiva_rechazado(client, admin_headers, base):
    area_id = base["area"]["id"]
    client.put(f"/api/areas/{area_id}", json={"nombre": "Inspección", "iniciales": "DAI", "is_active": False}, headers=admin_headers)
    res = client.post("/api/users", json={
        "nombres": "Luis", "apellidos": "Paz", "email": "luis@sae.gob.ec", "username": "luis",
        "password": "secreta123", "id_area": area_id, "id_rol": base["rol"]["id"],
    }, headers=admin_headers)
    assert res.status_code == 422


def test_horario_orden_y_uno_activo(client, admin_headers, base):
    malo = {"hora_ingreso": "09:00", "almuerzo": "08:00", "regreso_almuerzo": "14:00", "salida": "17:00"}
    assert client.post("/api/horarios", json=malo, headers=admin_headers).status_code == 422

    nuevo = {"hora_ingreso": "07:30", "almuerzo": "12:30", "regreso_almuerzo": "13:30", "salida": "16:30", "is_active": True}
    assert client.post("/api/horarios", json=nuevo, headers=admin_headers).status_code == 201
    activos = [h for h in client.get("/api/horarios", headers=admin_headers).json() if h["is_active"]]
    assert len(activos) == 1 and activos[0]["hora_ingreso"] == "07:30:00"


def test_jornada_completa_a_tiempo(client, monkeypatch, base):
    emp = base["emp"]
    r = timbrar_a(client, monkeypatch, emp, "07:55", "domicilio")
    assert r.status_code == 200 and r.json()["atraso"] is False and r.json()["lugar"] == "domicilio"
    assert timbrar_a(client, monkeypatch, emp, "13:05").json()["almuerzo"]
    r = timbrar_a(client, monkeypatch, emp, "13:30")
    assert r.json()["exceso_almuerzo"] is False
    assert timbrar_a(client, monkeypatch, emp, "17:01").json()["salida"]
    # Quinta marca
    assert timbrar_a(client, monkeypatch, emp, "17:30").status_code == 409


def test_reglas_de_horario(client, monkeypatch, base):
    emp = base["emp"]
    assert timbrar_a(client, monkeypatch, emp, "08:20").json()["atraso"] is True
    # Almuerzo antes de hora
    r = timbrar_a(client, monkeypatch, emp, "12:40")
    assert r.status_code == 422 and "13:00" in r.json()["detail"]
    timbrar_a(client, monkeypatch, emp, "13:00")
    # Regreso a los 31 minutos: se registra pero con exceso
    assert timbrar_a(client, monkeypatch, emp, "13:31").json()["exceso_almuerzo"] is True
    # Salida antes de hora
    r = timbrar_a(client, monkeypatch, emp, "16:59")
    assert r.status_code == 422 and "17:00" in r.json()["detail"]


def test_sin_almuerzo_pasa_directo_a_salida(client, monkeypatch, base):
    emp = base["emp"]
    timbrar_a(client, monkeypatch, emp, "08:00")
    monkeypatch.setattr(services, "ahora_local", lambda: datetime(2026, 12, 9, 15, 0))
    assert client.get("/api/biometrico/hoy", headers=emp).json()["siguiente"] == "salida"
    assert timbrar_a(client, monkeypatch, emp, "17:00").json()["salida"]


def test_empleado_solo_ve_sus_marcaciones(client, monkeypatch, admin_headers, base):
    timbrar_a(client, monkeypatch, base["emp"], "08:00")
    timbrar_a(client, monkeypatch, admin_headers, "08:10")
    assert len(client.get("/api/biometrico", headers=admin_headers).json()) == 2
    mias = client.get("/api/biometrico", headers=base["emp"]).json()
    assert len(mias) == 1 and mias[0]["user"]["nombres"] == "Ana"


def test_sin_horario_activo(client, monkeypatch, admin_headers):
    r = timbrar_a(client, monkeypatch, admin_headers, "08:00")
    assert r.status_code == 409


def test_refresh_reusado_al_instante_no_cierra_sesiones(client):
    from datetime import timedelta
    from app.routers import auth as auth_router

    client.post("/api/auth/login", data={"username": "admin", "password": "admin12345"})
    viejo = client.cookies.get("refresh_token")
    assert client.post("/api/auth/refresh").status_code == 200
    nuevo = client.cookies.get("refresh_token")

    # Otra pestana manda el token anterior segundos despues: se acepta y no cierra nada
    client.cookies.set("refresh_token", viejo)
    assert client.post("/api/auth/refresh").status_code == 200

    # Pasada la gracia, reusar un token viejo si cierra todas las sesiones
    client.cookies.set("refresh_token", viejo)
    auth_router.REFRESH_REUSE_GRACE = timedelta(0)
    try:
        assert client.post("/api/auth/refresh").status_code == 401
        client.cookies.set("refresh_token", nuevo)
        assert client.post("/api/auth/refresh").status_code == 401
    finally:
        auth_router.REFRESH_REUSE_GRACE = timedelta(seconds=30)


def test_olvido_de_salida_y_horas_extra(client, monkeypatch, admin_headers, base):
    emp = base["emp"]
    timbrar_a(client, monkeypatch, emp, "08:00")
    # Hasta las 18:00 todavía puede marcar la salida
    monkeypatch.setattr(services, "ahora_local", lambda: datetime(2026, 12, 9, 17, 59))
    hoy = client.get("/api/biometrico/hoy", headers=emp).json()
    assert hoy["siguiente"] == "salida" and hoy["olvido"] is None

    # Pasado el límite, el sistema la cierra a la hora del horario
    monkeypatch.setattr(services, "ahora_local", lambda: datetime(2026, 12, 9, 18, 1))
    hoy = client.get("/api/biometrico/hoy", headers=emp).json()
    assert hoy["siguiente"] is None
    olvido = hoy["olvido"]
    assert olvido["salida"].endswith("17:00:00") and olvido["salida_automatica"] is True

    # El admin lo ve en su panel apenas el empleado avisa horas extra
    assert client.get("/api/biometrico/dashboard", headers=emp).status_code == 403
    r = client.post(f"/api/biometrico/{olvido['id']}/aviso", json={"horas_extra": True, "nota": "Cierre de informe"}, headers=emp)
    assert r.json()["aviso_estado"] == "pendiente"
    assert client.post(f"/api/biometrico/{olvido['id']}/aviso", json={"horas_extra": False}, headers=emp).status_code == 409
    avisos = client.get("/api/biometrico/dashboard", headers=admin_headers).json()["avisos"]
    assert len(avisos) == 1 and avisos[0]["aviso_nota"] == "Cierre de informe"

    # El admin pone la hora real y el aviso queda resuelto
    assert client.put(f"/api/biometrico/{olvido['id']}/salida", json={"salida": "07:00"}, headers=admin_headers).status_code == 422
    r = client.put(f"/api/biometrico/{olvido['id']}/salida", json={"salida": "20:30"}, headers=admin_headers).json()
    assert r["salida"].endswith("20:30:00") and r["salida_automatica"] is False and r["aviso_estado"] == "resuelto"
    assert client.get("/api/biometrico/dashboard", headers=admin_headers).json()["avisos"] == []
    assert client.get("/api/biometrico/hoy", headers=emp).json()["olvido"] is None


def test_ingreso_despues_del_limite_rechazado(client, monkeypatch, base):
    r = timbrar_a(client, monkeypatch, base["emp"], "18:05")
    assert r.status_code == 422 and "18:00" in r.json()["detail"]


def test_cambiar_password(client, base):
    emp = base["emp"]
    r = client.post("/api/auth/password", json={"actual": "mala1234", "nueva": "nueva12345"}, headers=emp)
    assert r.status_code == 422
    assert client.post("/api/auth/password", json={"actual": "secreta123", "nueva": "nueva12345"}, headers=emp).status_code == 204
    assert client.post("/api/auth/login", data={"username": "ana", "password": "secreta123"}).status_code == 401
    assert client.post("/api/auth/login", data={"username": "ana", "password": "nueva12345"}).status_code == 200
