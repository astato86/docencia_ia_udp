import type { InputHTMLAttributes, TextareaHTMLAttributes } from "react";
import styles from "./Fields.module.css";

export function Input(props: InputHTMLAttributes<HTMLInputElement>) {
  return <input {...props} className={[styles.field, props.className].filter(Boolean).join(" ")} />;
}

export function Textarea(props: TextareaHTMLAttributes<HTMLTextAreaElement>) {
  return <textarea {...props} className={[styles.field, props.className].filter(Boolean).join(" ")} />;
}
