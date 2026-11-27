// Textos legibles para los códigos internos.

export const CATEGORY: Record<string, string> = {
  nuevo_siniestro: "Nuevo siniestro",
  aportar_documentacion: "Documentación",
  estado_siniestro: "Estado de siniestro",
  consulta_cobertura: "Consulta de cobertura",
  reclamacion: "Reclamación",
  gestion_poliza: "Gestión de póliza",
  otros: "Otros",
};

export const FLAG: Record<string, string> = {
  manipulacion: "Intento de manipulación",
  fuera_de_plazo: "Fuera de plazo",
  poliza_no_vigente: "Póliza no vigente",
  poliza_reciente: "Póliza reciente",
  importe_alto: "Importe alto · perito",
  identidad_no_verificada: "Identidad no verificada",
  cobertura_no_incluida: "Sin cobertura",
  documento_con_incidencias: "Documento con incidencias",
};

export const STATUS: Record<string, string> = {
  en_cola: "En cola",
  procesando: "Procesando",
  pendiente_revision: "Pendiente de revisión",
  cerrado: "Cerrado",
  error: "Error",
};

export const OUTCOME: Record<string, string> = {
  aprobado: "Aprobado",
  aprobado_con_cambios: "Aprobado con cambios",
  rechazado: "Rechazado",
  escalado: "Escalado a supervisor",
  respondido_automaticamente: "Respondido automáticamente",
};

export const ACTION: Record<string, string> = {
  abrir_siniestro: "Abrir siniestro",
  informar_cobertura: "Informar de la cobertura",
  informar_estado: "Informar del estado",
  adjuntar_documentacion: "Adjuntar al expediente",
  gestionar_reclamacion: "Gestionar reclamación",
  tramitar_gestion: "Tramitar gestión",
  descartar: "Descartar",
  comunicar_no_cobertura: "Comunicar que no hay cobertura",
  contactar_cliente: "Contactar con el titular",
};

export const NODE: Record<string, string> = {
  anonimizar: "Anonimización",
  clasificar: "Clasificación",
  identificar: "Identificación",
  hechos: "Hechos",
  adjuntos: "Adjuntos",
  cobertura: "Cobertura",
  reglas: "Reglas de negocio",
  borrador: "Borrador",
  revision: "Revisión",
};

export const label = (map: Record<string, string>, key: string | null | undefined) =>
  key ? (map[key] ?? key.replaceAll("_", " ")) : "—";

export const eur = (n: number | null | undefined) =>
  n == null ? "—" : n.toLocaleString("es-ES", { style: "currency", currency: "EUR" });

export const when = (iso: string | null | undefined) =>
  iso
    ? new Date(iso).toLocaleString("es-ES", { day: "2-digit", month: "short", hour: "2-digit", minute: "2-digit" })
    : "—";
