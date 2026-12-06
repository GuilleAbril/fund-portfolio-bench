import { useMutation } from "@tanstack/react-query";
import { useRef, useState, type DragEvent } from "react";

import {
  apiErrorMessage,
  importPortfolios,
  PORTFOLIO_TEMPLATE_URL,
} from "../api/client";
import type { ImportIssue, PortfolioImportResponse } from "../types";

interface Props {
  /** Recibe las carteras leídas para rellenar el formulario. */
  onImport: (result: PortfolioImportResponse) => void;
  /** Si ya hay fondos puestos, se pide confirmación antes de sustituirlos. */
  hasData: boolean;
}

const ACCEPT = ".xlsx,.csv,.tsv,.txt";

/** Agrupa los avisos: primero los generales y luego por cartera. */
function groupIssues(issues: ImportIssue[]): [string | null, string[]][] {
  const groups = new Map<string | null, string[]>();
  for (const issue of issues) {
    const list = groups.get(issue.portfolio) ?? [];
    list.push(issue.message);
    groups.set(issue.portfolio, list);
  }
  return [...groups.entries()].sort(([a], [b]) =>
    a === null ? -1 : b === null ? 1 : 0,
  );
}

/**
 * Importación de carteras: subir un .xlsx/.csv (botón o arrastrar), pegar
 * celdas copiadas de Excel/Google Sheets y descargar la plantilla.
 */
export function PortfolioImport({ onImport, hasData }: Props) {
  const fileRef = useRef<HTMLInputElement>(null);
  const [pasteOpen, setPasteOpen] = useState(false);
  const [pasteText, setPasteText] = useState("");
  const [dragging, setDragging] = useState(false);
  const [result, setResult] = useState<PortfolioImportResponse | null>(null);
  const [error, setError] = useState<string | null>(null);

  const mutation = useMutation({
    mutationFn: importPortfolios,
    onSuccess: (data) => {
      setResult(data);
      setError(null);
      setPasteOpen(false);
      setPasteText("");
      onImport(data);
    },
    onError: (err) => {
      setResult(null);
      setError(
        apiErrorMessage(
          err,
          "No se ha podido importar. ¿Está arrancado el backend?",
        ),
      );
    },
  });

  function submit(content: File | string) {
    if (
      hasData &&
      !window.confirm("Se sustituirán las carteras actuales. ¿Continuar?")
    ) {
      return;
    }
    mutation.mutate(content);
  }

  function onDrop(event: DragEvent<HTMLDivElement>) {
    event.preventDefault();
    setDragging(false);
    const file = event.dataTransfer.files[0];
    if (file) submit(file);
  }

  const loaded = result?.portfolios.filter((p) => p.holdings.length > 0).length ?? 0;

  return (
    <div
      className={`import-box ${dragging ? "dragging" : ""}`}
      onDragOver={(event) => {
        event.preventDefault();
        setDragging(true);
      }}
      onDragLeave={() => setDragging(false)}
      onDrop={onDrop}
    >
      <div className="import-bar">
        <span className="import-label">Cargar carteras:</span>
        <button
          type="button"
          className="period-btn"
          disabled={mutation.isPending}
          onClick={() => fileRef.current?.click()}
        >
          Subir archivo (.xlsx, .csv)
        </button>
        <button
          type="button"
          className={`period-btn ${pasteOpen ? "active" : ""}`}
          disabled={mutation.isPending}
          onClick={() => setPasteOpen((open) => !open)}
        >
          Pegar desde Excel / Sheets
        </button>
        <a className="period-btn" href={PORTFOLIO_TEMPLATE_URL} download>
          Descargar plantilla
        </a>
        <span className="import-hint">
          {mutation.isPending ? "Leyendo…" : "o arrastra el archivo aquí"}
        </span>
        <input
          ref={fileRef}
          type="file"
          accept={ACCEPT}
          hidden
          onChange={(event) => {
            const file = event.target.files?.[0];
            event.target.value = ""; // permite volver a subir el mismo archivo
            if (file) submit(file);
          }}
        />
      </div>

      {pasteOpen && (
        <div className="paste-panel">
          <p className="import-help">
            En tu hoja selecciona las celdas de las carteras, desde la fila de
            los nombres hasta el último fondo, cópialas (Ctrl+C) y pégalas aquí
            (Ctrl+V). Se cargan al pegar.
          </p>
          <textarea
            className="paste-area"
            rows={5}
            autoFocus
            placeholder={"Cartera 1\t\tCartera 2\nIE00B03HD191\t70\tIE00B03HD191\t40\n…"}
            value={pasteText}
            onChange={(event) => setPasteText(event.target.value)}
            onPaste={(event) => {
              const text = event.clipboardData.getData("text");
              if (text.trim()) {
                event.preventDefault();
                setPasteText(text);
                submit(text);
              }
            }}
          />
          <div className="paste-actions">
            <button
              type="button"
              className="period-btn"
              disabled={!pasteText.trim() || mutation.isPending}
              onClick={() => submit(pasteText)}
            >
              Cargar
            </button>
            <button
              type="button"
              className="period-btn"
              onClick={() => {
                setPasteOpen(false);
                setPasteText("");
              }}
            >
              Cancelar
            </button>
          </div>
        </div>
      )}

      {error && (
        <div className="banner error import-report">
          <button
            type="button"
            className="import-close"
            title="Cerrar"
            onClick={() => setError(null)}
          >
            ✕
          </button>
          {error}
        </div>
      )}

      {result && (
        <div
          className={`banner import-report ${result.issues.length ? "warn" : "ok"}`}
        >
          <button
            type="button"
            className="import-close"
            title="Cerrar"
            onClick={() => setResult(null)}
          >
            ✕
          </button>
          {result.issues.length === 0 ? (
            <>
              ✓ {loaded === 1 ? "Cargada 1 cartera" : `Cargadas ${loaded} carteras`}.
              Revisa y presiona &apos;Comparar carteras&apos;.
            </>
          ) : (
            <>
              <div>
                {loaded === 1 ? "Cargada 1 cartera" : `Cargadas ${loaded} carteras`}.
                Revisa estos avisos (lo que no se ha podido leer se ha dejado
                vacío para que lo completes a mano):
              </div>
              {groupIssues(result.issues).map(([portfolio, messages]) => (
                <div key={portfolio ?? "_general"} className="import-group">
                  {portfolio !== null && <strong>{portfolio}</strong>}
                  <ul>
                    {messages.map((message, i) => (
                      <li key={i}>{message}</li>
                    ))}
                  </ul>
                </div>
              ))}
            </>
          )}
        </div>
      )}
    </div>
  );
}
