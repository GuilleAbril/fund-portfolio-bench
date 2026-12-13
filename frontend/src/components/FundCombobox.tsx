import { createPortal } from "react-dom";
import { useQuery } from "@tanstack/react-query";
import { useEffect, useLayoutEffect, useMemo, useRef, useState, type KeyboardEvent } from "react";

import { fundsQuery } from "../api/client";
import type { Fund } from "../types";
import { matchesFund, searchTerms } from "../utils/fundSearch";

interface Props {
  value: Fund | null;
  onChange: (fund: Fund | null) => void;
  placeholder?: string;
  /** Oculta la X interna del combobox (la barra verde sigue visible). */
  hideClear?: boolean;
}

/** Máximo de sugerencias en el desplegable. */
const MAX_SUGGESTIONS = 20;

const label = (fund: Fund) => `${fund.name} - ${fund.isin}`;

/** Selector de fondo con autocompletado por ISIN o nombre. */
export function FundCombobox({ value, onChange, placeholder, hideClear }: Props) {
  const [text, setText] = useState(value ? label(value) : "");
  const [open, setOpen] = useState(false);
  const [highlight, setHighlight] = useState(0);
  const [listPos, setListPos] = useState<{ top: number; left: number; width: number } | null>(null);
  const boxRef = useRef<HTMLDivElement>(null);
  const listRef = useRef<HTMLUListElement>(null);

  useEffect(() => {
    setText(value ? label(value) : "");
  }, [value]);

  // Calcula posición fixed del dropdown para escapar cualquier overflow container
  useLayoutEffect(() => {
    if (!open || !boxRef.current) return;

    function update() {
      if (!boxRef.current) return;
      const rect = boxRef.current.getBoundingClientRect();
      setListPos({ top: rect.bottom + 4, left: rect.left, width: rect.width });
    }

    update();
    window.addEventListener("scroll", update, true);
    window.addEventListener("resize", update);
    return () => {
      window.removeEventListener("scroll", update, true);
      window.removeEventListener("resize", update);
    };
  }, [open]);

  useEffect(() => {
    function onDocClick(event: MouseEvent) {
      const target = event.target as Node;
      const insideBox = boxRef.current?.contains(target) ?? false;
      const insideList = listRef.current?.contains(target) ?? false;
      if (!insideBox && !insideList) setOpen(false);
    }
    document.addEventListener("mousedown", onDocClick);
    return () => document.removeEventListener("mousedown", onDocClick);
  }, []);

  const catalog = useQuery(fundsQuery);

  // Se busca en el catálogo ya descargado, sin llamar al backend.
  const suggestions = useMemo(() => {
    if (!open || (value && text === label(value))) return [];
    const terms = searchTerms(text);
    if (terms.length === 0) return [];
    return (catalog.data ?? [])
      .filter((fund) => matchesFund(fund, terms))
      .slice(0, MAX_SUGGESTIONS);
  }, [open, text, value, catalog.data]);

  function select(fund: Fund) {
    onChange(fund);
    setText(label(fund));
    setOpen(false);
  }

  function clear() {
    onChange(null);
    setText("");
    setOpen(false);
  }

  function onKeyDown(event: KeyboardEvent<HTMLInputElement>) {
    if (event.key === "ArrowDown") {
      event.preventDefault();
      if (!open) setOpen(true);
      else setHighlight((h) => Math.min(h + 1, suggestions.length - 1));
    } else if (event.key === "ArrowUp") {
      event.preventDefault();
      setHighlight((h) => Math.max(h - 1, 0));
    } else if (event.key === "Enter" && open && suggestions[highlight]) {
      event.preventDefault();
      select(suggestions[highlight]);
    } else if (event.key === "Escape") {
      setOpen(false);
    }
  }

  const dropdown =
    open && suggestions.length > 0 && listPos
      ? createPortal(
          <ul
            ref={listRef}
            className="combobox-list"
            style={{
              position: "fixed",
              top: listPos.top,
              left: listPos.left,
              width: listPos.width,
              zIndex: 9999,
            }}
          >
            {suggestions.map((fund, index) => (
              <li
                key={fund.isin}
                className={index === highlight ? "active" : ""}
                onMouseEnter={() => setHighlight(index)}
                onMouseDown={(event) => {
                  event.preventDefault();
                  select(fund);
                }}
              >
                <span className="combobox-name">{fund.name}</span>
                <span className="combobox-isin">{fund.isin}</span>
              </li>
            ))}
          </ul>,
          document.body,
        )
      : null;

  return (
    <div className="combobox" ref={boxRef}>
      <div className="combobox-input">
        <input
          value={text}
          placeholder={placeholder ?? "ISIN o nombre del fondo"}
          onChange={(event) => {
            setText(event.target.value);
            setOpen(true);
            setHighlight(0);
          }}
          onFocus={() => {
            setOpen(true);
            if (catalog.isError) void catalog.refetch();
          }}
          onKeyDown={onKeyDown}
        />
        {value && !hideClear && (
          <button
            type="button"
            className="combobox-clear"
            onClick={clear}
            title="Quitar fondo"
          >
            ✕
          </button>
        )}
        <span className="combobox-chevron">▾</span>
      </div>

      {dropdown}

      {value && (
        <div className="combobox-confirm">
          ✓ {value.name} — {value.isin}
        </div>
      )}
    </div>
  );
}
