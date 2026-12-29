// Command palette: jump to a screen or change the theme. A native dialog keeps focus inside it.
import { forwardRef, useEffect, useImperativeHandle, useRef, useState } from "react";

export const Palette = forwardRef(function Palette({ commands, onRun, onOpen }, ref) {
  const dialog = useRef(null);
  const list = useRef(null);
  const [needle, setNeedle] = useState("");
  const [index, setIndex] = useState(0);
  const items = commands.filter((c) => (c.label + " " + c.hint).toLowerCase().includes(needle.trim().toLowerCase()));
  const at = Math.max(0, Math.min(index, items.length - 1));

  useImperativeHandle(ref, () => ({
    toggle() {
      if (dialog.current.open) { dialog.current.close(); return; }
      onOpen();
      setNeedle("");
      setIndex(0);
      dialog.current.showModal();
    },
  }));
  useEffect(() => {
    const node = list.current.querySelector('[data-active="true"]');
    if (node) node.scrollIntoView({ block: "nearest" });
  });

  function run(command) {
    dialog.current.close();
    onRun(command);
  }
  function keys(event) {
    if (event.key === "ArrowDown" || event.key === "ArrowUp") {
      event.preventDefault();
      setIndex((at + (event.key === "ArrowDown" ? 1 : -1) + items.length) % (items.length || 1));
    } else if (event.key === "Enter" && items[at]) {
      event.preventDefault();
      run(items[at]);
    }
  }

  return (
    <dialog className="palette" id="palette" aria-label="Go to a screen or run a command" ref={dialog}
      onClick={(event) => { if (event.target === dialog.current) dialog.current.close(); }}>
      <input id="palette-input" type="text" role="combobox" aria-expanded="true" aria-controls="palette-list" aria-label="Search screens and commands"
        aria-activedescendant={items.length ? "cmd-" + at : ""} placeholder="Search screens and commands…" autoComplete="off" spellCheck={false}
        value={needle} onInput={(e) => { setNeedle(e.target.value); setIndex(0); }} onKeyDown={keys} />
      <ul id="palette-list" role="listbox" aria-label="Results" ref={list}>
        {items.length ? items.map((command, i) => (
          <li key={command.label} role="presentation">
            <button type="button" role="option" id={"cmd-" + i} tabIndex={-1} aria-selected={i === at} data-active={i === at} onClick={() => run(command)}>
              <span>{command.label}</span><span>{command.hint}</span>
            </button>
          </li>
        )) : <li className="none">No matching screen or command.</li>}
      </ul>
    </dialog>
  );
});
