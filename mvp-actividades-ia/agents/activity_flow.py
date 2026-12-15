"""Orquestador del módulo de actividades. Next.js lo invoca con un JSON por stdin y recibe un JSON por stdout.

Flujo de generación: valida parámetros → Agente de Actividades → Agente de Rúbricas → documento → Supabase.
Los errores se devuelven con mensajes seguros; el detalle técnico solo va a stderr (logs del servidor).
"""
import argparse
import base64
import json
import logging
import os
import re
import sys
from contextlib import closing

from activities import grading_agent, figure_commands, images, importer, logos, reuse, store, teacher_style
from activities.activity_agent import design_activity
from activities.clarification_agent import ask as ask_clarifications
from activities.agent_base import AgentFailed, OutOfScope
from activities.guards import ValidationError, as_dict, as_uuid, reject_unknown_keys
from activities.image_processing import MAX_UPLOAD_BYTES
from activities.params import (LIMITS, MODALITIES, activity_type, course_context, document_title, load_activity_types,
                               validate_generation_request, validate_rubric_params)
from activities.weights import weights_from_parts
from activities.docx_export import render_docx
from activities.pdf_base import INSTITUTION
from activities.pdf_export import DOCUMENTS, render_pdf
from activities.rubric_agent import design_rubric
from activities.schemas import build_rubric, validate_document

OWNER_PATTERN = re.compile(r"^[a-z0-9_.-]{1,64}$")
MAX_INPUT_BYTES = 200_000
MAX_IMAGE_INPUT_BYTES = MAX_UPLOAD_BYTES * 4 // 3 + 1_000
logger = logging.getLogger("activity_flow")


class NotFound(LookupError):
    pass


def require_course(connection, owner, course_id):
    row = store.get_course(connection, owner, as_uuid(course_id, "curso"))
    if not row:
        raise NotFound("Curso no encontrado.")
    return row


def wizard_options(connection, owner, payload):
    row = require_course(connection, owner, payload.get("courseId"))
    types = [{"id": item["id"], "titulo": item["titulo"], "descripcion": item["descripcion"], "requiereRubrica": item["requiereRubrica"],
              "pideDuracion": bool(item.get("pideDuracion")), "pideFechaEntrega": bool(item.get("pideFechaEntrega")),
              "pideCantidadPreguntas": bool(item.get("preguntas")), "minutosPorPregunta": item.get("minutosPorPregunta"),
              "dinamicas": [{key: dynamic[key] for key in ("id", "titulo", "descripcion", "pidePersonas")} for dynamic in item.get("dinamicas", [])]}
             for item in load_activity_types()]
    return {"course": {"id": row["id"], "name": row["name"], "code": row["code"], "contents": store.course_contents(row)},
            "activityTypes": types, "modalities": MODALITIES, "limits": LIMITS,
            "suggestedDiscounts": INSTITUTION["descuentosSugeridos"]}


def spend_guard(connection, owner):
    """Tope diario de ejecuciones de agentes por docente (ACTIVITY_DAILY_LIMIT, por defecto 25; 0 = sin tope)."""
    try:
        limit = int(os.environ.get("ACTIVITY_DAILY_LIMIT", "25"))
    except ValueError:
        limit = 25
    if limit > 0 and not store.register_run(connection, owner, limit):
        raise ValidationError(f"Alcanzaste el límite diario de {limit} generaciones con IA. Podrás crear más mañana.")


def generate(connection, owner, payload):
    request = as_dict(payload.get("request"), "solicitud")
    row = require_course(connection, owner, request.get("courseId"))
    params = validate_generation_request(request, store.course_contents(row))
    spend_guard(connection, owner)
    course = course_context(row)
    document = generate_document(course, params, style=teacher_style.active_rules(connection, owner))
    return store.insert_activity(connection, owner, row["id"], reuse.stored_from(params), document)


def clarify(connection, owner, payload):
    request = as_dict(payload.get("request"), "solicitud")
    row = require_course(connection, owner, request.get("courseId"))
    params = validate_generation_request(request, store.course_contents(row))
    spend_guard(connection, owner)
    return ask_clarifications(course_context(row), params)


def generate_document(course, params, base=None, changes="", previous_rubric=None, keep=None, style=None):
    """Con `base` crea una versión nueva de esa actividad aplicando `changes`."""
    output = design_activity(course, params, base=base, changes=changes, keep=keep, style=style)
    gender_feedback = output.pop("_genderFeedback", None)
    output["titulo"] = document_title(params["activityType"], course["nombre"], output["titulo"])
    rubric = None
    if params["rubric"]:
        levels, criteria = design_rubric(course, params, output, output["entregable"], previous=previous_rubric)
        rubric = rubric_from(params["rubric"], levels, criteria)
    activity = {
        "titulo": output["titulo"],
        "objetivo": output["objetivo"],
        "contenido": params["content"],
        "tipo": activity_kind(params["activityType"], params["dynamic"]),
        "personasPorGrupo": params["peoplePerGroup"],
        "modalidad": params["modality"],
        "duracionMinutos": params["durationMinutes"],
        "fechaEntrega": params["dueDate"],
    }
    document = {"actividad": activity, "guiaDocente": output["guiaDocente"], "entregable": output["entregable"], "rubrica": rubric}
    if gender_feedback is not None:
        document["genderFeedback"] = gender_feedback
    if style:
        document["conEstilo"] = True
    return document


def regenerate(connection, owner, payload):
    activity = require_activity(connection, owner, payload.get("activityId"), current_format=True)
    stored = store.stored_params(connection, owner, activity["id"])
    row = require_course(connection, owner, activity["courseId"])
    request = reuse.request_from_stored(activity, stored)
    request.update(as_dict(payload.get("request"), "solicitud"))
    params = validate_generation_request(request, store.course_contents(row))
    spend_guard(connection, owner)
    document = generate_document(course_context(row), params, style=teacher_style.active_rules(connection, owner))
    images.keep_images(activity["document"], document)
    return store.update_activity(connection, owner, activity["id"], document, reuse.stored_from(params))


def rubric_from(rubric_params: dict, levels, criteria) -> dict:
    enabled = rubric_params.get("discountsEnabled", bool(rubric_params["discounts"]))
    discounts = rubric_params["discounts"] if enabled else []
    if enabled and not discounts:
        discounts = INSTITUTION["descuentosSugeridos"]
    return build_rubric(levels, criteria, rubric_params["passPercent"], rubric_params["scale"], discounts)


def activity_kind(kind: dict, dynamic) -> dict:
    result = {"id": kind["id"], "nombre": kind["titulo"]}
    if dynamic:
        result["dinamica"] = {"id": dynamic["id"], "nombre": dynamic["titulo"]}
    return result


def require_activity(connection, owner, activity_id, current_format=False):
    activity = store.find_activity(connection, owner, as_uuid(activity_id, "actividad"))
    if not activity:
        raise NotFound("Actividad no encontrada.")
    if current_format and "entregable" not in activity["document"]:
        raise ValidationError("Esta actividad tiene un formato anterior. Elimínala y créala de nuevo.")
    return activity


def update(connection, owner, payload):
    activity = require_activity(connection, owner, payload.get("activityId"))
    document = validate_document(payload.get("document"))
    images.require_owned(connection, owner, activity["id"], document)
    updated = store.update_activity(connection, owner, activity["id"], document)
    images.purge_unused(connection, owner, activity["id"], document)
    return updated


def delete(connection, owner, payload):
    deleted = store.delete_activity(connection, owner, as_uuid(payload.get("activityId"), "actividad"))
    images.purge_orphans(connection, owner)
    return {"deleted": deleted}


def add_image(connection, owner, payload):
    activity = require_activity(connection, owner, payload.get("activityId"), current_format=True)
    try:
        data = base64.b64decode(payload.get("data") or "", validate=True)
    except (ValueError, TypeError):
        raise ValidationError("La imagen no se recibió correctamente.") from None
    return images.add(connection, owner, activity, data)


def figure_command(handler, needs_course=True):
    """Envuelve los comandos de figuras: exige actividad propia (y su curso, cuando el agente necesita contexto)."""
    def command(connection, owner, payload):
        activity = require_activity(connection, owner, payload.get("activityId"), current_format=True)
        if not needs_course:
            return handler(connection, owner, activity, payload)
        return handler(connection, owner, activity, payload, spend_guard, require_course(connection, owner, activity["courseId"]))
    return command


def get_image(connection, owner, payload):
    activity = require_activity(connection, owner, payload.get("activityId"))
    row = images.rows(connection, owner, activity["id"]).get(as_uuid(payload.get("imageId"), "imagen"))
    if not row:
        raise NotFound("Imagen no encontrada.")
    content = images.image_storage.download(row["storage_path"])
    return {"contentType": row["content_type"], "data": base64.b64encode(content).decode("ascii")}


def import_activity(connection, owner, payload):
    row = require_course(connection, owner, payload.get("courseId"))

    def build_rubric_for(course_row, request, output):
        params = {"content": request["content"], "modality": request["modality"], "rubric": request["rubric"]}
        levels, criteria = design_rubric(course_context(course_row), params, output, output["entregable"])
        return rubric_from(request["rubric"], levels, criteria)

    return importer.import_activity(connection, owner, payload, row, spend_guard, build_rubric_for)


def reuse_options(connection, owner, payload):
    return reuse.options(connection, owner, require_activity(connection, owner, payload.get("activityId"), current_format=True))


def reuse_activity(connection, owner, payload):
    activity = require_activity(connection, owner, payload.get("activityId"), current_format=True)
    row = require_course(connection, owner, payload.get("courseId"))

    def build(course_row, params, base, changes, previous_rubric, keep):
        return generate_document(course_context(course_row), params, base, changes, previous_rubric, keep)

    return reuse.reuse(connection, owner, activity, payload, row, spend_guard, build)


def question_count(document: dict) -> int | None:
    """Preguntas de la actividad (Prueba, Tarea, Laboratorio): la rúbrica tiene una fila por cada una."""
    kind = activity_type(document["actividad"]["tipo"]["id"])
    return len(document["entregable"]["secciones"]) or None if kind.get("preguntas") else None


def question_weights(rubric, document: dict, stored: dict):
    """En una prueba los puntos ya están impresos: al regenerar la rúbrica mandan los pesos guardados (o los que
    resultan de sus partes). En tareas y laboratorios el docente decide los pesos."""
    kind = activity_type(document["actividad"]["tipo"]["id"])
    if not (kind.get("puntajePorPregunta") and question_count(document)):
        return rubric
    saved = (stored.get("rubric") or {})
    count = question_count(document)
    if len(saved.get("questionWeights") or []) == count:
        return as_dict(rubric, "rúbrica") | {"questionWeights": saved["questionWeights"], "extraCriteria": saved.get("extraCriteria", [])}
    derived = weights_from_parts(document["entregable"]["secciones"])
    return as_dict(rubric, "rúbrica") | {"questionWeights": derived, "extraCriteria": []} if derived else rubric


def regenerate_rubric(connection, owner, payload):
    """Reutiliza el paso «Rúbrica»: vuelve a ejecutar solo el Agente de Rúbricas sobre la actividad guardada."""
    activity = require_activity(connection, owner, payload.get("activityId"), current_format=True)
    if not activity["document"].get("rubrica"):
        raise ValidationError("Esta actividad no lleva rúbrica.")
    document = activity["document"]
    stored = store.stored_params(connection, owner, activity["id"])
    rubric = validate_rubric_params(question_weights(payload.get("rubric"), document, stored), question_count(document))
    row = store.get_course(connection, owner, activity["courseId"])
    if not row:
        raise NotFound("Curso no encontrado.")
    spend_guard(connection, owner)
    params = {"content": document["actividad"]["contenido"], "modality": document["actividad"]["modalidad"], "rubric": rubric}
    levels, criteria = design_rubric(course_context(row), params, document["actividad"], document["entregable"])
    document["rubrica"] = rubric_from(rubric, levels, criteria)
    return store.update_activity(connection, owner, activity["id"], document, stored | {"rubric": rubric})


def export_pdf(connection, owner, payload):
    """Exporta «entregable» (estudiante), «rubrica» o «pauta» (solo pruebas) en PDF o, con format=docx, en Word editable."""
    which, file_format = payload.get("doc", "entregable"), payload.get("format", "pdf")
    if which not in DOCUMENTS or file_format not in ("pdf", "docx"):
        raise ValidationError("Documento no válido.")
    activity = require_activity(connection, owner, payload.get("activityId"), current_format=True)
    row = store.get_course(connection, owner, activity["courseId"])
    course = course_context(row) if row else {}
    kind = next((item for item in load_activity_types() if item["id"] == activity["document"]["actividad"]["tipo"]["id"]), {})
    pictures = images.contents(connection, owner, activity) if which == "entregable" else {}
    logo = logos.selected_content(connection, owner)
    try:
        content = (render_pdf if file_format == "pdf" else render_docx)(activity["document"], course, kind, which, pictures, logo)
    except ValueError as error:
        raise ValidationError(str(error)) from None
    return {"filename": f"{which}-{activity['id'][:8]}.{file_format}", "pdf": base64.b64encode(content).decode("ascii")}


def grade_submission(connection, owner, payload):
    reject_unknown_keys(payload, {"command", "owner", "activityId", "submission", "keyPdf"}, "corrección")
    activity = require_activity(connection, owner, payload.get("activityId"), current_format=True)
    return grading_agent.correct(activity["document"], payload, lambda: spend_guard(connection, owner))


COMMANDS = {
    "grade-submission": grade_submission,
    "clarify": clarify,
    "wizard-options": wizard_options,
    "generate": generate,
    "regenerate": regenerate,
    "list": lambda connection, owner, payload: store.list_activities(connection, owner, as_uuid(payload.get("courseId"), "curso")),
    "get": lambda connection, owner, payload: require_activity(connection, owner, payload.get("activityId")),
    "update": update,
    "regenerate-rubric": regenerate_rubric,
    "delete": delete,
    "add-image": add_image,
    "add-diagram": figure_command(figure_commands.diagram),
    "add-illustration": figure_command(figure_commands.illustration, needs_course=False),
    "image-questions": figure_command(figure_commands.questions),
    "get-image": get_image,
    "reuse-options": reuse_options,
    "reuse": reuse_activity,
    "import-activity": import_activity,
    "style-get": lambda connection, owner, payload: teacher_style.options(connection, owner),
    "style-learn": lambda connection, owner, payload: teacher_style.learn(connection, owner, payload, spend_guard),
    "style-save": teacher_style.save,
    "logo-list": lambda connection, owner, payload: logos.overview(connection, owner),
    "logo-add": logos.add,
    "logo-select": logos.select,
    "logo-delete": logos.delete,
    "logo-get": logos.content,
    "style-delete": lambda connection, owner, payload: teacher_style.delete(connection, owner),
    "export-pdf": export_pdf,
}


def execute(database_or_input: str, raw_input: str | None = None) -> dict:
    """Ejecuta un comando usando DATABASE_URL.

    `raw_input` se conserva como argumento opcional para que integraciones
    antiguas no fallen durante la transición; nunca se usa una ruta de base
    local ni se abre SQLite.
    """
    raw_input = database_or_input if raw_input is None else raw_input
    size = len(raw_input.encode("utf-8"))
    if size > MAX_IMAGE_INPUT_BYTES:
        return {"ok": False, "code": "validation", "message": "La solicitud es demasiado grande."}
    try:
        payload = as_dict(json.loads(raw_input), "solicitud")
        command, owner = payload.get("command"), payload.get("owner")
        if size > MAX_INPUT_BYTES and command not in ("grade-submission", "add-image", "import-activity", "style-learn", "logo-add"):
            return {"ok": False, "code": "validation", "message": "La solicitud es demasiado grande."}
        if command not in COMMANDS or not isinstance(owner, str) or not OWNER_PATTERN.match(owner):
            return {"ok": False, "code": "validation", "message": "Solicitud inválida."}
        with closing(store.connect()) as connection, connection:
            return {"ok": True, "data": COMMANDS[command](connection, owner, payload)}
    except json.JSONDecodeError:
        return {"ok": False, "code": "validation", "message": "Solicitud inválida."}
    except ValidationError as error:
        return {"ok": False, "code": "validation", "message": str(error)}
    except NotFound as error:
        return {"ok": False, "code": "not_found", "message": str(error)}
    except OutOfScope as error:
        logger.warning("Solicitud fuera de alcance: %s", error)
        return {"ok": False, "code": "out_of_scope", "message": "Los agentes solo crean actividades y rúbricas del curso. Revisa la descripción e inténtalo de nuevo."}
    except AgentFailed as error:
        logger.error("%s", error)
        return {"ok": False, "code": "agent_failed", "message": "Los agentes no lograron generar una propuesta válida. Inténtalo nuevamente."}
    except Exception:  # noqa: BLE001 - nunca exponer detalles internos al cliente
        logger.exception("Error interno en activity_flow")
        return {"ok": False, "code": "internal", "message": "No se pudo procesar la solicitud en este momento."}


def main():
    parser = argparse.ArgumentParser()
    args = parser.parse_args()
    sys.stdin.reconfigure(encoding="utf-8")
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    print(json.dumps(execute(sys.stdin.read()), ensure_ascii=False))


if __name__ == "__main__":
    main()
