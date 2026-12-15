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


def test_tolerancia_de_ingreso(client, monkeypatch, base):
    # Con 5 minutos de tolerancia (por defecto), 08:05 todavía es a tiempo
    assert timbrar_a(client, monkeypatch, base["emp"], "08:05").json()["atraso"] is False


def test_tolerancia_configurable(client, monkeypatch, admin_headers, base):
    horario = client.get("/api/horarios", headers=admin_headers).json()[0]
    client.put(f"/api/horarios/{horario['id']}", json={**horario, "minutos_tolerancia": 0}, headers=admin_headers)
    assert timbrar_a(client, monkeypatch, base["emp"], "08:01").json()["atraso"] is True


def test_salida_automatica(client, monkeypatch, admin_headers, base):
    emp = base["emp"]
    timbrar_a(client, monkeypatch, emp, "08:00")
    # Hasta las 17:05 todavía puede marcar la salida
    monkeypatch.setattr(services, "ahora_local", lambda: datetime(2026, 12, 9, 17, 5))
    assert client.get("/api/biometrico/hoy", headers=emp).json()["siguiente"] == "salida"

    # Pasado el cierre, el sistema la pone a la hora del horario
    monkeypatch.setattr(services, "ahora_local", lambda: datetime(2026, 12, 9, 17, 6))
    hoy = client.get("/api/biometrico/hoy", headers=emp).json()
    assert hoy["siguiente"] is None
    assert hoy["registro"]["salida"].endswith("17:00:00") and hoy["registro"]["salida_automatica"] is True

    # El admin puede corregirla
    reg_id = hoy["registro"]["id"]
    assert client.put(f"/api/biometrico/{reg_id}/salida", json={"salida": "07:00"}, headers=admin_headers).status_code == 422
    r = client.put(f"/api/biometrico/{reg_id}/salida", json={"salida": "17:03"}, headers=admin_headers).json()
    assert r["salida"].endswith("17:03:00") and r["salida_automatica"] is False


def test_permisos_y_notificaciones(client, monkeypatch, admin_headers, base):
    emp = base["emp"]
    monkeypatch.setattr(services, "ahora_local", lambda: datetime(2026, 12, 9, 10, 0))
    pedir = lambda data, h=emp: client.post("/api/permisos", json={"motivo": "Cita médica", **data}, headers=h)

    # Solo a futuro
    assert pedir({"fecha": "2026-12-08"}).status_code == 422
    assert pedir({"fecha": "2026-12-09"}).status_code == 422
    assert pedir({"fecha": "2026-12-09", "hora_desde": "09:00", "hora_hasta": "11:00"}).status_code == 422
    assert pedir({"fecha": "2026-12-10", "hora_desde": "11:00"}).status_code == 422
    assert pedir({"fecha": "2026-12-09", "hora_desde": "15:00", "hora_hasta": "16:00"}).status_code == 201
    p = pedir({"fecha": "2026-12-10"}).json()
    assert p["estado"] == "pendiente"

    # Al admin le llega la notificación
    notis = client.get("/api/notificaciones", headers=admin_headers).json()
    assert len(notis) == 2 and "Ana Mora" in notis[0]["mensaje"] and not notis[0]["leida"]
    client.post("/api/notificaciones/leidas", headers=admin_headers)
    assert all(n["leida"] for n in client.get("/api/notificaciones", headers=admin_headers).json())

    # El empleado no aprueba ni ve los de otros
    assert client.put(f"/api/permisos/{p['id']}/revisar", json={"aprobado": True}, headers=emp).status_code == 403
    assert client.get("/api/biometrico/dashboard", headers=admin_headers).json()["permisos_pendientes"] == 2
    r = client.put(f"/api/permisos/{p['id']}/revisar", json={"aprobado": True}, headers=admin_headers).json()
    assert r["estado"] == "aprobado" and r["revisor"]["nombres"] == "Administrador"
    assert client.put(f"/api/permisos/{p['id']}/revisar", json={"aprobado": False}, headers=admin_headers).status_code == 409
    assert "aprobado" in client.get("/api/notificaciones", headers=emp).json()[0]["mensaje"]

    # Un admin no se aprueba a sí mismo
    propio = pedir({"fecha": "2026-12-11"}, admin_headers).json()
    assert client.put(f"/api/permisos/{propio['id']}/revisar", json={"aprobado": True}, headers=admin_headers).status_code == 403
    assert len(client.get("/api/permisos", headers=emp).json()) == 2


def test_editar_y_eliminar_permiso(client, monkeypatch, admin_headers, base):
    emp = base["emp"]
    monkeypatch.setattr(services, "ahora_local", lambda: datetime(2026, 12, 9, 10, 0))
    p = client.post("/api/permisos", json={"fecha": "2026-12-10", "motivo": "Trámite"}, headers=emp).json()

    # Mientras está pendiente el dueño lo edita; nadie más
    r = client.put(f"/api/permisos/{p['id']}", json={"fecha": "2026-12-11", "hora_desde": "08:00", "hora_hasta": "10:00", "motivo": "Trámite"}, headers=emp)
    assert r.status_code == 200 and r.json()["hora_desde"] == "08:00:00"
    assert client.put(f"/api/permisos/{p['id']}", json={"fecha": "2026-12-11", "motivo": "X"*5}, headers=admin_headers).status_code == 403
    assert client.put(f"/api/permisos/{p['id']}", json={"fecha": "2026-12-01", "motivo": "Trámite"}, headers=emp).status_code == 422

    # Revisado ya no se edita, pero sí se elimina
    client.put(f"/api/permisos/{p['id']}/revisar", json={"aprobado": True}, headers=admin_headers)
    assert client.put(f"/api/permisos/{p['id']}", json={"fecha": "2026-12-12", "motivo": "Trámite"}, headers=emp).status_code == 409
    assert client.delete(f"/api/permisos/{p['id']}", headers=emp).status_code == 204
    assert client.get("/api/permisos", headers=emp).json() == []

    # El admin elimina el de otro y al empleado le llega el aviso
    otro = client.post("/api/permisos", json={"fecha": "2026-12-10", "motivo": "Trámite"}, headers=emp).json()
    assert client.delete(f"/api/permisos/{otro['id']}", headers=admin_headers).status_code == 204
    assert "eliminó tu permiso" in client.get("/api/notificaciones", headers=emp).json()[0]["mensaje"]


def test_ingreso_despues_del_limite_rechazado(client, monkeypatch, base):
    r = timbrar_a(client, monkeypatch, base["emp"], "17:06")
    assert r.status_code == 422 and "17:05" in r.json()["detail"]


def test_cambiar_password(client, base):
    emp = base["emp"]
    r = client.post("/api/auth/password", json={"actual": "mala1234", "nueva": "nueva12345"}, headers=emp)
    assert r.status_code == 422
    assert client.post("/api/auth/password", json={"actual": "secreta123", "nueva": "nueva12345"}, headers=emp).status_code == 204
    assert client.post("/api/auth/login", data={"username": "ana", "password": "secreta123"}).status_code == 401
    assert client.post("/api/auth/login", data={"username": "ana", "password": "nueva12345"}).status_code == 200


def test_borrar_notificaciones(client, monkeypatch, admin_headers, base):
    monkeypatch.setattr(services, "ahora_local", lambda: datetime(2026, 12, 9, 10, 0))
    for dia in ("2026-12-10", "2026-12-11", "2026-12-12"):
        client.post("/api/permisos", json={"fecha": dia, "motivo": "Trámite"}, headers=base["emp"])
    notis = client.get("/api/notificaciones", headers=admin_headers).json()
    assert len(notis) == 3

    # Una por una, y nadie borra las de otro
    assert client.delete(f"/api/notificaciones/{notis[0]['id']}", headers=base["emp"]).status_code == 204
    assert len(client.get("/api/notificaciones", headers=admin_headers).json()) == 3
    client.delete(f"/api/notificaciones/{notis[0]['id']}", headers=admin_headers)
    assert len(client.get("/api/notificaciones", headers=admin_headers).json()) == 2
    # Todas de una
    assert client.delete("/api/notificaciones", headers=admin_headers).status_code == 204
    assert client.get("/api/notificaciones", headers=admin_headers).json() == []


def test_suscripcion_push(client, admin_headers, base):
    sub = {"endpoint": "https://push.example.com/abc", "p256dh": "clave", "auth": "secreto"}
    assert client.get("/api/push/clave").json() == {"clave": None}  # en tests no hay llaves VAPID
    assert client.post("/api/push/suscripcion", json={**sub, "endpoint": "http://inseguro"}, headers=base["emp"]).status_code == 422
    assert client.post("/api/push/suscripcion", json=sub, headers=base["emp"]).status_code == 204
    # El mismo navegador pasa a otro usuario sin duplicarse
    assert client.post("/api/push/suscripcion", json=sub, headers=admin_headers).status_code == 204
    assert client.post("/api/push/baja", json={"endpoint": sub["endpoint"]}, headers=admin_headers).status_code == 204
    assert client.get("/api/notificaciones/stream").status_code == 401


def test_avisos_se_cierran_al_atender_el_permiso(client, monkeypatch, admin_headers, base):
    monkeypatch.setattr(services, "ahora_local", lambda: datetime(2026, 12, 9, 10, 0))
    # Un segundo admin, para ver que la revisión de uno cierra el aviso del otro
    client.post("/api/users", json={
        "nombres": "Rosa", "apellidos": "Vera", "email": "rosa@sae.gob.ec", "username": "rosa",
        "password": "secreta123", "id_area": base["area"]["id"], "id_rol": base["rol"]["id"], "is_admin": True,
    }, headers=admin_headers)
    rosa = auth(client, "rosa", "secreta123")
    p = client.post("/api/permisos", json={"fecha": "2026-12-10", "motivo": "Trámite"}, headers=base["emp"]).json()
    assert [n["leida"] for n in client.get("/api/notificaciones", headers=rosa).json()] == [False]

    client.put(f"/api/permisos/{p['id']}/revisar", json={"aprobado": True}, headers=admin_headers)
    assert [n["leida"] for n in client.get("/api/notificaciones", headers=rosa).json()] == [True]
    # Al empleado sí le llega la respuesta como nueva
    assert client.get("/api/notificaciones", headers=base["emp"]).json()[0]["leida"] is False

    # Si el empleado lo elimina, la respuesta también deja de salir como nueva
    client.delete(f"/api/permisos/{p['id']}", headers=base["emp"])
    assert all(n["leida"] for n in client.get("/api/notificaciones", headers=base["emp"]).json())


def test_responsable_de_area_aprueba(client, monkeypatch, admin_headers, base):
    monkeypatch.setattr(services, "ahora_local", lambda: datetime(2026, 12, 9, 10, 0))
    nuevo = lambda u, area: client.post("/api/users", json={
        "nombres": u.title(), "apellidos": "Prueba", "email": f"{u}@sae.gob.ec", "username": u,
        "password": "secreta123", "id_area": area, "id_rol": base["rol"]["id"],
    }, headers=admin_headers).json()
    area = base["area"]
    jefe = nuevo("jefe", area["id"])
    jefatura = client.post("/api/roles", json={"role_name": "Director de área", "nivel": "jefatura"}, headers=admin_headers).json()
    otra = client.post("/api/areas", json={"nombre": "Laboratorios", "iniciales": "DAL"}, headers=admin_headers).json()
    nuevo("ajeno", otra["id"])

    # Responsable inválido y válido
    datos = {"nombre": area["nombre"], "iniciales": area["iniciales"]}
    assert client.put(f"/api/areas/{area['id']}", json={**datos, "responsable_id": 9999}, headers=admin_headers).status_code == 422
    # Sin cargo de jefatura no puede ser responsable
    assert client.put(f"/api/areas/{area['id']}", json={**datos, "responsable_id": jefe["id"]}, headers=admin_headers).status_code == 422
    client.put(f"/api/users/{jefe['id']}", json={"id_rol": jefatura["id"]}, headers=admin_headers)
    r = client.put(f"/api/areas/{area['id']}", json={**datos, "responsable_id": jefe["id"]}, headers=admin_headers).json()
    assert r["responsable"]["nombres"] == "Jefe"

    jefe_h, ajeno_h = auth(client, "jefe", "secreta123"), auth(client, "ajeno", "secreta123")
    p = client.post("/api/permisos", json={"fecha": "2026-12-10", "motivo": "Trámite"}, headers=base["emp"]).json()
    # Al jefe del área le llega el aviso y lo ve en su lista; al de otra área no
    assert "pide permiso" in client.get("/api/notificaciones", headers=jefe_h).json()[0]["mensaje"]
    assert client.get("/api/notificaciones", headers=ajeno_h).json() == []
    assert [x["id"] for x in client.get("/api/permisos", headers=jefe_h).json()] == [p["id"]]
    assert client.get("/api/permisos", headers=ajeno_h).json() == []

    assert client.put(f"/api/permisos/{p['id']}/revisar", json={"aprobado": True}, headers=ajeno_h).status_code == 403
    assert client.put(f"/api/permisos/{p['id']}/revisar", json={"aprobado": True}, headers=jefe_h).json()["estado"] == "aprobado"
    # El jefe no aprueba el suyo
    propio = client.post("/api/permisos", json={"fecha": "2026-12-11", "motivo": "Trámite"}, headers=jefe_h).json()
    assert client.put(f"/api/permisos/{propio['id']}/revisar", json={"aprobado": True}, headers=jefe_h).status_code == 403

    # El Director Ejecutivo (nivel ejecutivo) recibe el aviso y aprueba el permiso del jefe, de cualquier área
    ejecutivo = client.post("/api/roles", json={"role_name": "Director Ejecutivo", "nivel": "ejecutivo"}, headers=admin_headers).json()
    de = nuevo("director", otra["id"])
    client.put(f"/api/users/{de['id']}", json={"id_rol": ejecutivo["id"]}, headers=admin_headers)
    de_h = auth(client, "director", "secreta123")
    otro = client.post("/api/permisos", json={"fecha": "2026-12-12", "motivo": "Trámite"}, headers=jefe_h).json()
    assert any("Jefe" in n["mensaje"] for n in client.get("/api/notificaciones", headers=de_h).json())
    assert len(client.get("/api/permisos", headers=de_h).json()) == 3
    assert client.put(f"/api/permisos/{otro['id']}/revisar", json={"aprobado": True}, headers=de_h).json()["estado"] == "aprobado"
