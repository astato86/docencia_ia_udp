import { runActivityFlow } from "../../../../../modules/shared/server/activityFlow";
import { acquireGenerationSlot, errorResponse, flowResponse, guardRequest, isUuid } from "../../../../../modules/shared/server/requestGuards";

export const runtime = "nodejs";
export const maxDuration = 180;

const limit = 4 * 1024 * 1024;
const encode = async (file: File) => Buffer.from(await file.arrayBuffer()).toString("base64");

export async function POST(request: Request, context: { params: Promise<{ activityId: string }> }) {
  const guard = await guardRequest(request, { mutation: true });
  if (guard.error) return guard.error;
  const { activityId } = await context.params;
  if (!isUuid(activityId)) return errorResponse(404, "Actividad no encontrada");
  if (!request.headers.get("content-type")?.toLowerCase().startsWith("multipart/form-data")) {
    return errorResponse(415, "Se requiere un formulario con PDF.");
  }
  const size = Number(request.headers.get("content-length"));
  if (!Number.isSafeInteger(size) || size <= 0 || size > limit + 64000) {
    return errorResponse(413, "Los archivos juntos deben pesar como máximo 4 MB.");
  }
  const form = await request.formData().catch(() => null);
  if (!form || [...form.keys()].some(k => !["submission", "keyPdf"].includes(k) || form.getAll(k).length !== 1)) {
    return errorResponse(400, "Formulario inválido.");
  }
  const submission = form.get("submission");
  const key = form.get("keyPdf");
  if (!(submission instanceof File) || !submission.size || (key !== null && !(key instanceof File))) {
    return errorResponse(400, "Selecciona la entrega en PDF.");
  }
  if (submission.size + (key?.size ?? 0) > limit) return errorResponse(413, "Los archivos superan 4 MB.");
  const slot = acquireGenerationSlot(guard.owner);
  if ("error" in slot) return slot.error;
  let spent = false;
  try {
    const result = await runActivityFlow("grade-submission", guard.owner, {
      activityId, submission: await encode(submission), keyPdf: key?.size ? await encode(key) : null,
    });
    spent = result.ok || !["validation", "not_found"].includes(result.code);
    return flowResponse(result);
  } finally {
    slot.release(spent);
  }
}
