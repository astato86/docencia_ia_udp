import { GradingPanel } from "./GradingPanel";
import Link from "next/link";
import { EXAM_TYPES, type StoredActivity } from "../shared/activityTypes";
import { ActivityActions } from "./ActivityActions";
import { RenewalReport } from "./RenewalReport";
import { dueDateLabel, RubricSection, StudentHandoutSection, TeacherGuideSection } from "./ActivitySections";

/** Vista de solo lectura: guía docente (si aplica), entregable del estudiante y rúbrica (si aplica). */
export function ActivityView({ activity }: { activity: StoredActivity }) {
  const { actividad, guiaDocente, entregable, rubrica } = activity.document;
  const handoutNumber = guiaDocente ? 2 : 1;
  return <>
    <div className="page-heading">
      <div>
        <span className="eyebrow">{[actividad.tipo.nombre, actividad.tipo.dinamica?.nombre, actividad.modalidad, actividad.duracionMinutos ? `${actividad.duracionMinutos} min` : null,
          actividad.fechaEntrega ? `entrega: ${dueDateLabel(actividad.fechaEntrega)}` : null,
          actividad.personasPorGrupo ? `${actividad.personasPorGrupo} personas por grupo` : null].filter(Boolean).join(" · ").toUpperCase()}</span>
        <h1>{actividad.titulo}</h1>
        <p>Contenido: {actividad.contenido}</p>
      </div>
      {entregable && <ActivityActions activityId={activity.id} courseId={activity.courseId} hasRubric={Boolean(rubrica)} hasKey={entregable.secciones.some((section) => Boolean(section.pauta))} />}
    </div>

    {!entregable ? <div className="activity-card">
      <p className="notice error">Esta actividad se creó con el formato anterior (sin guía docente ni entregable separados). Elimínala y créala de nuevo.</p>
      <ActivityActions activityId={activity.id} courseId={activity.courseId} hasRubric={false} legacy />
    </div> : <>
      <p className="type-hint" role="note">Contenido generado o apoyado por IA: la persona responsable debe revisarlo,
        corregirlo y aprobarlo antes de usarlo en clase, sobre todo el código, los ejemplos y la pauta de corrección.
        Puedes corregirlo con «Editar contenido».</p>
      <p className="section-note">El logo de PDF y Word se elige en <Link href="/settings">Configuración</Link> (por defecto, el de la UDP).</p>
      {activity.document.conEstilo && <p className="section-note">Escrita siguiendo tu guía de estilo de «Mi agente».</p>}
      {activity.document.renovacion && <RenewalReport renewal={activity.document.renovacion} />}
      {activity.document.importacion && <section className="feedback-card activity-card">
        <h2>Importada desde «{activity.document.importacion.archivo}»</h2>
        <ul className="detail-list">{activity.document.importacion.avisos.map((note, index) => <li key={index}>{note}</li>)}</ul>
      </section>}
      {rubrica && <GradingPanel activityId={activity.id} title={actividad.titulo} rubric={rubrica}
        hasKey={entregable.secciones.length > 0 && entregable.secciones.every(s => Boolean(s.pauta?.trim()))} />}
      {guiaDocente && <TeacherGuideSection guide={guiaDocente} />}
      <StudentHandoutSection activityId={activity.id} handout={entregable} objective={actividad.objetivo} number={handoutNumber}
        dueDate={actividad.fechaEntrega} exam={EXAM_TYPES.includes(actividad.tipo.id)} scale={rubrica?.escala ?? "nota"} />
      {rubrica ? <RubricSection rubric={rubrica} number={handoutNumber + 1} />
        : <p className="type-hint">Esta actividad no se califica, por lo que no tiene rúbrica.</p>}
    </>}
  </>;
}
