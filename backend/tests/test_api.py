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
    return {"area": area, "rol": rol, "emp": auth(client, "ana.mora", "secreta123")}


DAY_WORK = [{"descripcion": "Revisión de expedientes", "horas": 8}]


def punch_at(client, monkeypatch, headers, hhmm, lugar="oficina", actividades=DAY_WORK):
    h, m = map(int, hhmm.split(":"))
    monkeypatch.setattr(services, "local_now", lambda: datetime(2026, 12, 9, h, m))
    return client.post("/api/biometrico/timbrar", json={"lugar": lugar, "actividades": actividades}, headers=headers)


def test_login_and_token(client):
    assert client.post("/api/auth/login", data={"username": "admin", "password": "mala"}).status_code == 401
    assert client.get("/api/areas").status_code == 401


def test_catalogs_crud_and_access(client, admin_headers, base):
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


def test_employee_with_inactive_area_rejected(client, admin_headers, base):
    area_id = base["area"]["id"]
    client.put(f"/api/areas/{area_id}", json={"nombre": "Inspección", "iniciales": "DAI", "is_active": False}, headers=admin_headers)
    res = client.post("/api/users", json={
        "nombres": "Luis", "apellidos": "Paz", "email": "luis@sae.gob.ec", "username": "luis",
        "password": "secreta123", "id_area": area_id, "id_rol": base["rol"]["id"],
    }, headers=admin_headers)
    assert res.status_code == 422


def test_schedule_order_and_single_active(client, admin_headers, base):
    bad = {"hora_ingreso": "09:00", "almuerzo": "08:00", "regreso_almuerzo": "14:00", "salida": "17:00"}
    assert client.post("/api/horarios", json=bad, headers=admin_headers).status_code == 422

    new_user = {"hora_ingreso": "07:30", "almuerzo": "12:30", "regreso_almuerzo": "13:30", "salida": "16:30", "is_active": True}
    assert client.post("/api/horarios", json=new_user, headers=admin_headers).status_code == 201
    active_ones = [h for h in client.get("/api/horarios", headers=admin_headers).json() if h["is_active"]]
    assert len(active_ones) == 1 and active_ones[0]["hora_ingreso"] == "07:30:00"


def test_full_day_on_time(client, monkeypatch, base):
    emp = base["emp"]
    r = punch_at(client, monkeypatch, emp, "07:55", "domicilio")
    assert r.status_code == 200 and r.json()["atraso"] is False and r.json()["lugar"] == "domicilio"
    assert punch_at(client, monkeypatch, emp, "13:05").json()["almuerzo"]
    r = punch_at(client, monkeypatch, emp, "13:30")
    assert r.json()["exceso_almuerzo"] is False
    assert punch_at(client, monkeypatch, emp, "17:01").json()["salida"]
    # Quinta marca
    assert punch_at(client, monkeypatch, emp, "17:30").status_code == 409


def test_schedule_rules(client, monkeypatch, base):
    emp = base["emp"]
    assert punch_at(client, monkeypatch, emp, "08:20").json()["atraso"] is True
    # Almuerzo antes de hora
    r = punch_at(client, monkeypatch, emp, "12:40")
    assert r.status_code == 422 and "13:00" in r.json()["detail"]
    punch_at(client, monkeypatch, emp, "13:00")
    # Regreso a los 31 minutos: se registra pero con exceso
    assert punch_at(client, monkeypatch, emp, "13:31").json()["exceso_almuerzo"] is True
    # Salida antes de hora
    r = punch_at(client, monkeypatch, emp, "16:59")
    assert r.status_code == 422 and "17:00" in r.json()["detail"]


def test_no_lunch_goes_to_clock_out(client, monkeypatch, base):
    emp = base["emp"]
    punch_at(client, monkeypatch, emp, "08:00")
    monkeypatch.setattr(services, "local_now", lambda: datetime(2026, 12, 9, 15, 0))
    assert client.get("/api/biometrico/hoy", headers=emp).json()["siguiente"] == "salida"
    assert punch_at(client, monkeypatch, emp, "17:00").json()["salida"]


def employee(client, admin_headers, area_id, rol_id, nombres="Luis", apellidos="Paz"):
    client.post("/api/users", json={
        "nombres": nombres, "apellidos": apellidos, "email": f"{nombres.lower()}@sae.gob.ec",
        "password": "secreta123", "id_area": area_id, "id_rol": rol_id,
    }, headers=admin_headers)
    return auth(client, f"{nombres.lower()}.{apellidos.lower()}", "secreta123")


def test_employee_sees_only_own_records(client, monkeypatch, admin_headers, base):
    punch_at(client, monkeypatch, base["emp"], "08:00")
    punch_at(client, monkeypatch, employee(client, admin_headers, base["area"]["id"], base["rol"]["id"]), "08:10")
    assert len(client.get("/api/biometrico", headers=admin_headers).json()) == 2
    mine = client.get("/api/biometrico", headers=base["emp"]).json()
    assert len(mine) == 1 and mine[0]["user"]["nombres"] == "Ana"


def test_without_active_schedule(client, monkeypatch, admin_headers):
    area = client.post("/api/areas", json={"nombre": "Inspección", "iniciales": "DAI"}, headers=admin_headers).json()
    rol = client.post("/api/roles", json={"role_name": "Técnico"}, headers=admin_headers).json()
    r = punch_at(client, monkeypatch, employee(client, admin_headers, area["id"], rol["id"]), "08:00")
    assert r.status_code == 409


def test_refresh_reused_instantly_keeps_sessions(client):
    from datetime import timedelta
    from app.routers import auth as auth_router

    client.post("/api/auth/login", data={"username": "admin", "password": "admin12345"})
    old = client.cookies.get("refresh_token")
    assert client.post("/api/auth/refresh").status_code == 200
    new_user = client.cookies.get("refresh_token")

    # Otra pestana manda el token anterior segundos despues: se acepta y no cierra nada
    client.cookies.set("refresh_token", old)
    assert client.post("/api/auth/refresh").status_code == 200

    # Pasada la gracia, reusar un token viejo si cierra todas las sesiones
    client.cookies.set("refresh_token", old)
    auth_router.REFRESH_REUSE_GRACE = timedelta(0)
    try:
        assert client.post("/api/auth/refresh").status_code == 401
        client.cookies.set("refresh_token", new_user)
        assert client.post("/api/auth/refresh").status_code == 401
    finally:
        auth_router.REFRESH_REUSE_GRACE = timedelta(seconds=30)


def test_clock_in_tolerance(client, monkeypatch, base):
    # Con 5 minutos de tolerancia (por defecto), 08:05 todavía es a tiempo
    assert punch_at(client, monkeypatch, base["emp"], "08:05").json()["atraso"] is False


def test_configurable_tolerance(client, monkeypatch, admin_headers, base):
    schedule = client.get("/api/horarios", headers=admin_headers).json()[0]
    client.put(f"/api/horarios/{schedule['id']}", json={**schedule, "minutos_tolerancia": 0}, headers=admin_headers)
    assert punch_at(client, monkeypatch, base["emp"], "08:01").json()["atraso"] is True


def test_automatic_clock_out(client, monkeypatch, admin_headers, base):
    emp = base["emp"]
    punch_at(client, monkeypatch, emp, "08:00")
    # Hasta las 17:05 todavía puede marcar la salida
    monkeypatch.setattr(services, "local_now", lambda: datetime(2026, 12, 9, 17, 5))
    assert client.get("/api/biometrico/hoy", headers=emp).json()["siguiente"] == "salida"

    # Pasado el cierre, el sistema la pone a la hora del horario
    monkeypatch.setattr(services, "local_now", lambda: datetime(2026, 12, 9, 17, 6))
    today = client.get("/api/biometrico/hoy", headers=emp).json()
    assert today["siguiente"] is None
    assert today["registro"]["salida"].endswith("17:00:00") and today["registro"]["salida_automatica"] is True

    # El admin puede corregirla
    record_id = today["registro"]["id"]
    assert client.put(f"/api/biometrico/{record_id}/salida", json={"salida": "07:00"}, headers=admin_headers).status_code == 422
    r = client.put(f"/api/biometrico/{record_id}/salida", json={"salida": "17:03"}, headers=admin_headers).json()
    assert r["salida"].endswith("17:03:00") and r["salida_automatica"] is False


def test_permissions_and_notifications(client, monkeypatch, admin_headers, base):
    emp = base["emp"]
    monkeypatch.setattr(services, "local_now", lambda: datetime(2026, 12, 9, 10, 0))
    request_permission = lambda data, h=emp: client.post("/api/permisos", json={"motivo": "Cita médica", **data}, headers=h)

    # Solo a futuro
    assert request_permission({"fecha": "2026-12-08"}).status_code == 422
    assert request_permission({"fecha": "2026-12-09"}).status_code == 422
    assert request_permission({"fecha": "2026-12-09", "hora_desde": "09:00", "hora_hasta": "11:00"}).status_code == 422
    assert request_permission({"fecha": "2026-12-10", "hora_desde": "11:00"}).status_code == 422
    assert request_permission({"fecha": "2026-12-09", "hora_desde": "15:00", "hora_hasta": "16:00"}).status_code == 201
    p = request_permission({"fecha": "2026-12-10"}).json()
    assert p["estado"] == "pendiente"

    # Al admin le llega la notificación
    items = client.get("/api/notificaciones", headers=admin_headers).json()
    assert len(items) == 2 and "Ana Mora" in items[0]["mensaje"] and not items[0]["leida"]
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
    own = request_permission({"fecha": "2026-12-11"}, admin_headers).json()
    assert client.put(f"/api/permisos/{own['id']}/revisar", json={"aprobado": True}, headers=admin_headers).status_code == 403
    assert len(client.get("/api/permisos", headers=emp).json()) == 2


def test_update_and_remove_permission(client, monkeypatch, admin_headers, base):
    emp = base["emp"]
    monkeypatch.setattr(services, "local_now", lambda: datetime(2026, 12, 9, 10, 0))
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
    other = client.post("/api/permisos", json={"fecha": "2026-12-10", "motivo": "Trámite"}, headers=emp).json()
    assert client.delete(f"/api/permisos/{other['id']}", headers=admin_headers).status_code == 204
    assert "eliminó tu permiso" in client.get("/api/notificaciones", headers=emp).json()[0]["mensaje"]


def test_clock_in_after_limit_rejected(client, monkeypatch, base):
    r = punch_at(client, monkeypatch, base["emp"], "17:06")
    assert r.status_code == 422 and "17:05" in r.json()["detail"]


def test_change_password(client, base):
    emp = base["emp"]
    r = client.post("/api/auth/password", json={"actual": "mala1234", "nueva": "nueva12345"}, headers=emp)
    assert r.status_code == 422
    assert client.post("/api/auth/password", json={"actual": "secreta123", "nueva": "nueva12345"}, headers=emp).status_code == 204
    assert client.post("/api/auth/login", data={"username": "ana.mora", "password": "secreta123"}).status_code == 401
    assert client.post("/api/auth/login", data={"username": "ANA.Mora", "password": "nueva12345"}).status_code == 200


def test_delete_notifications(client, monkeypatch, admin_headers, base):
    monkeypatch.setattr(services, "local_now", lambda: datetime(2026, 12, 9, 10, 0))
    for day in ("2026-12-10", "2026-12-11", "2026-12-12"):
        client.post("/api/permisos", json={"fecha": day, "motivo": "Trámite"}, headers=base["emp"])
    items = client.get("/api/notificaciones", headers=admin_headers).json()
    assert len(items) == 3

    # Una por una, y nadie borra las de otro
    assert client.delete(f"/api/notificaciones/{items[0]['id']}", headers=base["emp"]).status_code == 204
    assert len(client.get("/api/notificaciones", headers=admin_headers).json()) == 3
    client.delete(f"/api/notificaciones/{items[0]['id']}", headers=admin_headers)
    assert len(client.get("/api/notificaciones", headers=admin_headers).json()) == 2
    # Todas de una
    assert client.delete("/api/notificaciones", headers=admin_headers).status_code == 204
    assert client.get("/api/notificaciones", headers=admin_headers).json() == []


def test_push_subscription(client, admin_headers, base):
    sub = {"endpoint": "https://push.example.com/abc", "p256dh": "clave", "auth": "secreto"}
    assert client.get("/api/push/clave").json() == {"clave": None}  # en tests no hay llaves VAPID
    assert client.post("/api/push/suscripcion", json={**sub, "endpoint": "http://inseguro"}, headers=base["emp"]).status_code == 422
    assert client.post("/api/push/suscripcion", json=sub, headers=base["emp"]).status_code == 204
    # El mismo navegador pasa a otro usuario sin duplicarse
    assert client.post("/api/push/suscripcion", json=sub, headers=admin_headers).status_code == 204
    assert client.post("/api/push/baja", json={"endpoint": sub["endpoint"]}, headers=admin_headers).status_code == 204
    assert client.get("/api/notificaciones/stream").status_code == 401


def test_notices_close_when_permission_handled(client, monkeypatch, admin_headers, base):
    monkeypatch.setattr(services, "local_now", lambda: datetime(2026, 12, 9, 10, 0))
    # Un segundo admin, para ver que la revisión de uno cierra el aviso del otro
    client.post("/api/users", json={
        "nombres": "Rosa", "apellidos": "Vera", "email": "rosa@sae.gob.ec", "username": "rosa",
        "password": "secreta123", "id_area": base["area"]["id"], "id_rol": base["rol"]["id"], "is_admin": True,
    }, headers=admin_headers)
    second_admin = auth(client, "rosa.vera", "secreta123")
    p = client.post("/api/permisos", json={"fecha": "2026-12-10", "motivo": "Trámite"}, headers=base["emp"]).json()
    assert [n["leida"] for n in client.get("/api/notificaciones", headers=second_admin).json()] == [False]

    client.put(f"/api/permisos/{p['id']}/revisar", json={"aprobado": True}, headers=admin_headers)
    assert [n["leida"] for n in client.get("/api/notificaciones", headers=second_admin).json()] == [True]
    # Al empleado sí le llega la respuesta como nueva
    assert client.get("/api/notificaciones", headers=base["emp"]).json()[0]["leida"] is False

    # Si el empleado lo elimina, la respuesta también deja de salir como nueva
    client.delete(f"/api/permisos/{p['id']}", headers=base["emp"])
    assert all(n["leida"] for n in client.get("/api/notificaciones", headers=base["emp"]).json())


def test_area_manager_approves(client, monkeypatch, admin_headers, base):
    monkeypatch.setattr(services, "local_now", lambda: datetime(2026, 12, 9, 10, 0))
    new_user = lambda u, area: client.post("/api/users", json={
        "nombres": u.title(), "apellidos": "Prueba", "email": f"{u}@sae.gob.ec", "username": u,
        "password": "secreta123", "id_area": area, "id_rol": base["rol"]["id"],
    }, headers=admin_headers).json()
    area = base["area"]
    manager = new_user("jefe", area["id"])
    manager_role = client.post("/api/roles", json={"role_name": "Director de área", "nivel": "jefatura"}, headers=admin_headers).json()
    other_area = client.post("/api/areas", json={"nombre": "Laboratorios", "iniciales": "DAL"}, headers=admin_headers).json()
    new_user("ajeno", other_area["id"])

    # Responsable inválido y válido
    area_data = {"nombre": area["nombre"], "iniciales": area["iniciales"]}
    assert client.put(f"/api/areas/{area['id']}", json={**area_data, "responsable_id": 9999}, headers=admin_headers).status_code == 422
    # Sin cargo de jefatura no puede ser responsable
    assert client.put(f"/api/areas/{area['id']}", json={**area_data, "responsable_id": manager["id"]}, headers=admin_headers).status_code == 422
    client.put(f"/api/users/{manager['id']}", json={"id_rol": manager_role["id"]}, headers=admin_headers)
    r = client.put(f"/api/areas/{area['id']}", json={**area_data, "responsable_id": manager["id"]}, headers=admin_headers).json()
    assert r["responsable"]["nombres"] == "Jefe"

    manager_h, outsider_h = auth(client, "jefe.prueba", "secreta123"), auth(client, "ajeno.prueba", "secreta123")
    p = client.post("/api/permisos", json={"fecha": "2026-12-10", "motivo": "Trámite"}, headers=base["emp"]).json()
    # Al jefe del área le llega el aviso y lo ve en su lista; al de otra área no
    assert "pide permiso" in client.get("/api/notificaciones", headers=manager_h).json()[0]["mensaje"]
    assert client.get("/api/notificaciones", headers=outsider_h).json() == []
    assert [x["id"] for x in client.get("/api/permisos", headers=manager_h).json()] == [p["id"]]
    assert client.get("/api/permisos", headers=outsider_h).json() == []

    assert client.put(f"/api/permisos/{p['id']}/revisar", json={"aprobado": True}, headers=outsider_h).status_code == 403
    assert client.put(f"/api/permisos/{p['id']}/revisar", json={"aprobado": True}, headers=manager_h).json()["estado"] == "aprobado"
    # El jefe no aprueba el suyo
    own = client.post("/api/permisos", json={"fecha": "2026-12-11", "motivo": "Trámite"}, headers=manager_h).json()
    assert client.put(f"/api/permisos/{own['id']}/revisar", json={"aprobado": True}, headers=manager_h).status_code == 403

    # El Director Ejecutivo (nivel ejecutivo) recibe el aviso y aprueba el permiso del jefe, de cualquier área
    executive_role = client.post("/api/roles", json={"role_name": "Director Ejecutivo", "nivel": "ejecutivo"}, headers=admin_headers).json()
    executive_user = new_user("director", other_area["id"])
    client.put(f"/api/users/{executive_user['id']}", json={"id_rol": executive_role["id"]}, headers=admin_headers)
    executive_h = auth(client, "director.prueba", "secreta123")
    other = client.post("/api/permisos", json={"fecha": "2026-12-12", "motivo": "Trámite"}, headers=manager_h).json()
    assert any("Jefe" in n["mensaje"] for n in client.get("/api/notificaciones", headers=executive_h).json())
    assert len(client.get("/api/permisos", headers=executive_h).json()) == 3
    assert client.put(f"/api/permisos/{other['id']}/revisar", json={"aprobado": True}, headers=executive_h).json()["estado"] == "aprobado"


def test_delete_only_when_unused(client, monkeypatch, admin_headers, base):
    # Área y rol en uso no se eliminan; sin uso, sí
    assert client.delete(f"/api/areas/{base['area']['id']}", headers=admin_headers).status_code == 409
    assert client.delete(f"/api/roles/{base['rol']['id']}", headers=admin_headers).status_code == 409
    free = client.post("/api/areas", json={"nombre": "Análisis", "iniciales": "DAA"}, headers=admin_headers).json()
    assert client.delete(f"/api/areas/{free['id']}", headers=admin_headers).status_code == 204
    assert all(a["id"] != free["id"] for a in client.get("/api/areas", headers=admin_headers).json())

    # El horario activo no se elimina; uno inactivo, sí
    active = client.get("/api/horarios", headers=admin_headers).json()[0]
    assert client.delete(f"/api/horarios/{active['id']}", headers=admin_headers).status_code == 409
    spare = client.post("/api/horarios", json={**{k: active[k] for k in ("hora_ingreso", "almuerzo", "regreso_almuerzo", "salida")},
                                                "minutos_almuerzo": 30, "is_active": False}, headers=admin_headers).json()
    assert client.delete(f"/api/horarios/{spare['id']}", headers=admin_headers).status_code == 204

    # Empleado con marcaciones no se elimina; uno sin marcaciones (con un permiso pendiente), sí
    assert punch_at(client, monkeypatch, base["emp"], "08:00").status_code == 200
    monkeypatch.setattr(services, "local_now", lambda: datetime(2026, 12, 9, 10, 0))
    emp_id = client.get("/api/auth/me", headers=base["emp"]).json()["id"]
    assert client.delete(f"/api/users/{emp_id}", headers=admin_headers).status_code == 409
    new = client.post("/api/users", json={
        "nombres": "Temporal", "apellidos": "Prueba", "email": "tmp@sae.gob.ec", "username": "tmp",
        "password": "secreta123", "id_area": base["area"]["id"], "id_rol": base["rol"]["id"],
    }, headers=admin_headers).json()
    client.post("/api/permisos", json={"fecha": "2026-12-10", "motivo": "Trámite"}, headers=auth(client, "temporal.prueba", "secreta123"))
    assert client.delete(f"/api/users/{new['id']}", headers=admin_headers).status_code == 204
    assert client.get(f"/api/users/{new['id']}", headers=admin_headers).status_code == 404
    me = client.get("/api/auth/me", headers=admin_headers).json()["id"]
    assert client.delete(f"/api/users/{me}", headers=admin_headers).status_code == 409


def test_username_from_name(client, admin_headers, base):
    new = lambda n, a, area: client.post("/api/users", json={
        "nombres": n, "apellidos": a, "email": f"{n.split()[0].lower()}{len(a)}x@sae.gob.ec",
        "password": "secreta123", "id_area": area, "id_rol": base["rol"]["id"],
    }, headers=admin_headers).json()
    area = base["area"]["id"]
    first = new("Lánder Xavier", "López Peña", area)
    assert first["username"] == "lander.lopez"
    # Mismo nombre: se numera
    assert new("Lander", "Lopez", area)["username"] == "lander.lopez2"
    # Cambiar de área no cambia el usuario
    other = client.post("/api/areas", json={"nombre": "Certificación", "iniciales": "DAC"}, headers=admin_headers).json()
    r = client.put(f"/api/users/{first['id']}", json={"id_area": other["id"]}, headers=admin_headers).json()
    assert r["username"] == "lander.lopez"
    assert auth(client, "Lander.Lopez", "secreta123")


def test_admin_account_cannot_punch(client, admin_headers):
    assert client.post("/api/biometrico/timbrar", json={"lugar": "oficina"}, headers=admin_headers).status_code == 403


def test_admin_keeps_username(client, admin_headers, base):
    me = client.get("/api/auth/me", headers=admin_headers).json()
    r = client.put(f"/api/users/{me['id']}", json={"id_area": base["area"]["id"]}, headers=admin_headers).json()
    assert r["username"] == "admin"


def test_automatic_lunch_return(client, monkeypatch, admin_headers, base):
    # Horario base: almuerzo desde 13:00, regreso hasta 14:00, 30 min, cierre 5 min
    emp = base["emp"]
    punch_at(client, monkeypatch, emp, "08:00")
    punch_at(client, monkeypatch, emp, "13:10")
    # Antes del límite (14:05) sigue en almuerzo
    monkeypatch.setattr(services, "local_now", lambda: datetime(2026, 12, 9, 14, 5))
    assert client.get("/api/biometrico/hoy", headers=emp).json()["registro"]["regreso_almuerzo"] is None
    # Pasado el límite el sistema pone el regreso a los 30 min permitidos y lo siguiente es la salida
    r = punch_at(client, monkeypatch, emp, "17:00").json()
    assert r["regreso_almuerzo"].endswith("13:40:00") and r["regreso_automatico"] and not r["exceso_almuerzo"]
    assert r["salida"].endswith("17:00:00") and not r["salida_automatica"]


def test_activities_on_clock_out(client, monkeypatch, admin_headers, base):
    emp = base["emp"]
    punch_at(client, monkeypatch, emp, "08:00")
    # Sin actividades o pasándose de 8 h no deja marcar la salida
    assert punch_at(client, monkeypatch, emp, "17:00", actividades=[]).status_code == 422
    two = [{"descripcion": "Inspección", "horas": 5}, {"descripcion": "Informe", "horas": 3.5}]
    assert punch_at(client, monkeypatch, emp, "17:00", actividades=two).status_code == 422
    two[1]["horas"] = 3
    r = punch_at(client, monkeypatch, emp, "17:00", actividades=two)
    assert r.status_code == 200 and [a["horas"] for a in r.json()["actividades"]] == [5, 3]
    # El admin ve las actividades de todos; otro empleado no las ve
    assert len(client.get("/api/biometrico/actividades", headers=admin_headers).json()) == 1
    other = employee(client, admin_headers, base["area"]["id"], base["rol"]["id"])
    assert client.get("/api/biometrico/actividades", headers=other).json() == []


def test_permission_hours_reduce_activity_hours(client, monkeypatch, admin_headers, base):
    emp = base["emp"]
    monkeypatch.setattr(services, "local_now", lambda: datetime(2026, 12, 8, 9, 0))
    p = client.post("/api/permisos", json={"fecha": "2026-12-09", "hora_desde": "14:00", "hora_hasta": "16:30", "motivo": "Cita médica"}, headers=emp).json()
    client.put(f"/api/permisos/{p['id']}/revisar", json={"aprobado": True}, headers=admin_headers)
    punch_at(client, monkeypatch, emp, "08:00")
    assert client.get("/api/biometrico/hoy", headers=emp).json()["horas_actividades"] == 5.5
    assert punch_at(client, monkeypatch, emp, "17:00").status_code == 422
    assert punch_at(client, monkeypatch, emp, "17:00", actividades=[{"descripcion": "Informe", "horas": 5.5}]).status_code == 200


def test_admin_cannot_fix_own_clock_out(client, monkeypatch, admin_headers, base):
    rosa = {"nombres": "Rosa", "apellidos": "Vera", "email": "rosa@sae.gob.ec", "password": "secreta123",
            "id_area": base["area"]["id"], "id_rol": base["rol"]["id"], "is_admin": True}
    client.post("/api/users", json=rosa, headers=admin_headers)
    rosa_h = auth(client, "rosa.vera", "secreta123")
    rec = punch_at(client, monkeypatch, rosa_h, "08:00").json()
    assert client.put(f"/api/biometrico/{rec['id']}/salida", json={"salida": "17:00"}, headers=rosa_h).status_code == 403
    assert client.put(f"/api/biometrico/{rec['id']}/salida", json={"salida": "17:00"}, headers=admin_headers).status_code == 200


def test_auto_clock_out_leaves_activities_pending(client, monkeypatch, admin_headers, base):
    from datetime import date
    from app import models
    monkeypatch.setattr(models, "ACTIVITIES_SINCE", date(2026, 12, 1))
    monkeypatch.setattr(services, "ACTIVITIES_SINCE", date(2026, 12, 1))
    emp = base["emp"]
    rec = punch_at(client, monkeypatch, emp, "08:00").json()
    # Al día siguiente la jornada ya se cerró sola: queda pendiente y le llega un aviso
    monkeypatch.setattr(services, "local_now", lambda: datetime(2026, 12, 10, 8, 0))
    today = client.get("/api/biometrico/hoy", headers=emp).json()
    assert [p["registro"]["id"] for p in today["pendientes"]] == [rec["id"]]
    notices = client.get("/api/notificaciones", headers=emp).json()
    assert notices[0]["biometrico_id"] == rec["id"] and not notices[0]["leida"]
    url = f"/api/biometrico/{rec['id']}/actividades"
    assert client.post(url, json={"actividades": []}, headers=emp).status_code == 422
    r = client.post(url, json={"actividades": DAY_WORK}, headers=emp).json()
    assert r["actividades_pendientes"] is False
    assert client.get("/api/biometrico/hoy", headers=emp).json()["pendientes"] == []
    assert client.get("/api/notificaciones", headers=emp).json()[0]["leida"]
    assert client.post(url, json={"actividades": DAY_WORK}, headers=emp).status_code == 409
