"""Applies a downloaded example to the app: opens its tool and fills in its inputs.

An example is data, not code. This module reads an example's ``action`` and
does only these things, each against an allow-list:

* ``import``       parse GenBank/FASTA files from the example and save them to the project
* ``library``      also add those records to the shared local library
* ``open_record``  show one record in the Workspace
* ``tabs``         switch to tabs by their visible names
* ``select``       pick a record in a combo box, by accession
* ``select_list``  select records in a list, by accession
* ``fill``         put text into input fields (text, a file's path, a folder's path,
                   a file's text, or a FASTA file's bare sequence)
* ``check``        tick or untick check boxes
* ``call``         run one of a few named methods that take an example file path
* ``step``         go to a step of a wizard

It never presses Run: the learner does that.
"""

from __future__ import annotations

import logging
import re
from pathlib import Path
from typing import Dict, List, Optional

from PySide6.QtWidgets import (
    QAbstractButton,
    QComboBox,
    QLineEdit,
    QListWidget,
    QPlainTextEdit,
    QTabWidget,
    QTextEdit,
    QWidget,
)

from genetool.services.examples_service import Example, ExamplesError, local_file

log = logging.getLogger(__name__)

#: Methods an example may call, per tool. Each takes one example file path.
ALLOWED_CALLS: Dict[str, set] = {
    "specificity": {"register_reference_path", "import_panel_path"},
}

_FILLABLE = (QLineEdit, QTextEdit, QPlainTextEdit)


def _plain(label: str) -> str:
    return label.replace("&&", "\x00").replace("&", "").replace("\x00", "&").strip()


def _fasta_sequence(text: str) -> str:
    return "".join(l.strip() for l in text.splitlines() if l.strip() and not l.startswith(">"))


def _resolve(value, root: Optional[Path]) -> str:
    if isinstance(value, str):
        return value
    if isinstance(value, dict) and len(value) == 1:
        kind, rel = next(iter(value.items()))
        p = local_file(str(rel), root)
        if kind == "path":
            return str(p)
        if kind == "dir":
            return str(p)
        if kind == "text_of":
            return p.read_text(encoding="utf-8")
        if kind == "seq_of":
            return _fasta_sequence(p.read_text(encoding="utf-8"))
    raise ExamplesError(f"Unrecognised value in example: {value!r}")


def parse_records(path: Path):
    """Parses an example's GenBank or FASTA file into SequenceRecords."""
    from genetool.core.parsers import FastaParser, GenBankParser

    text = path.read_text(encoding="utf-8")
    if path.suffix.lower() in (".gb", ".gbk", ".genbank") or text.lstrip().startswith("LOCUS"):
        records = GenBankParser.parse_string(text)
    else:
        records = FastaParser.parse_string(text)
        for rec in records:
            # FASTA has no organism field; examples write "<id> <Genus species> ...".
            words = (rec.description or "").split()
            if (not rec.organism or rec.organism == "Unknown") and len(words) >= 3 \
                    and re.fullmatch(r"[A-Z][a-z]+", words[1]) and re.fullmatch(r"[a-z]+", words[2]):
                rec.organism = f"{words[1]} {words[2]}"
    for rec in records:
        rec.metadata = dict(rec.metadata or {})
        rec.metadata["genetool_example"] = True
    return records


class ExampleRunner:
    def __init__(self, main_window, root: Optional[Path] = None):
        self.win = main_window
        self.root = root

    # The views by their navigation keys.
    def view(self, tool: str) -> QWidget:
        v = getattr(self.win, f"view_{tool}", None)
        if v is None:
            raise ExamplesError(f"This GeneTool has no '{tool}' tool; update GeneTool to run this example.")
        return v

    def apply(self, ex: Example) -> List[str]:
        """Opens the example's tool and fills it in. Returns notes for the learner."""
        act = ex.action or {}
        notes: List[str] = []
        view = self.view(ex.tool)
        imported = self._import(act, ex) if act.get("import") else {}

        self.win.navigate_to(ex.tool)

        if "step" in act and hasattr(view, "_set_step"):
            view._set_step(int(act["step"]))
        for tab in act.get("tabs", []):
            if not self._select_tab(view, str(tab)):
                notes.append(f"Could not find the '{tab}' tab.")
        if act.get("open_record") and hasattr(view, "set_active_record"):
            acc = str(act["open_record"])
            view.set_active_record(imported.get(acc, acc))
        if act.get("select"):
            # Reload once, before any selection: a reload resets every combo
            # in the view, so reloading per combo undid the earlier picks.
            for m in ("reload_sequences", "reload_record_list"):
                if hasattr(view, m):
                    getattr(view, m)()
                    break
        for attr, acc in (act.get("select") or {}).items():
            combo = self._widget(view, attr, QComboBox)
            if not self._select_combo(combo, str(acc)):
                notes.append(f"{acc} is not in the list; was it imported?")
        for attr, accs in (act.get("select_list") or {}).items():
            lst = self._widget(view, attr, QListWidget)
            self._select_list(lst, [str(a) for a in accs])
        for attr, value in (act.get("fill") or {}).items():
            w = self._widget(view, attr, _FILLABLE)
            text = _resolve(value, self.root)
            if isinstance(w, QLineEdit):
                w.setText(text)
            else:
                w.setPlainText(text)
        for attr, state in (act.get("check") or {}).items():
            self._widget(view, attr, QAbstractButton).setChecked(bool(state))
        for call in act.get("call", []):
            method = str(call.get("method", ""))
            if method not in ALLOWED_CALLS.get(ex.tool, set()):
                raise ExamplesError(f"Example asks for an action GeneTool does not allow: {method!r}")
            getattr(view, method)(local_file(str(call["path"]), self.root))
        return notes

    # ------------------------------------------------------------------ helpers

    def _import(self, act: dict, ex: Example) -> Dict[str, str]:
        """Saves the example's records to the project. Returns accession -> record id."""
        ids: Dict[str, str] = {}
        to_library = bool(act.get("library"))
        for rel in act["import"]:
            for rec in parse_records(local_file(str(rel), self.root)):
                self.win.project.db.save_record(rec)
                if to_library:
                    self.win.library.add_record(rec)
                for key in (rec.accession_version, rec.accession, rec.id):
                    if key:
                        ids[key] = rec.id
        if to_library:
            try:
                from genetool.services.library_service import LibraryService
                LibraryService().notify_changed()
            except Exception as e:  # listeners are UI refreshes; never fatal
                log.warning("Library refresh after example import failed: %s", e)
        return ids

    @staticmethod
    def _widget(view: QWidget, attr: str, kinds):
        if not re.fullmatch(r"[a-z][a-z0-9_]*", attr):
            raise ExamplesError(f"Example names an invalid field: {attr!r}")
        w = getattr(view, attr, None)
        if not isinstance(w, kinds):
            raise ExamplesError(f"Example names a field this GeneTool does not have: {attr!r}")
        return w

    @staticmethod
    def _select_tab(view: QWidget, name: str) -> bool:
        target = name.strip().lower()  # names are written as shown, with a single '&'
        for tw in view.findChildren(QTabWidget):
            for i in range(tw.count()):
                if _plain(tw.tabText(i)).lower() == target:
                    tw.setCurrentIndex(i)
                    # A tab nested inside another tab page: show the outer pages too.
                    inner, outer = tw, tw.parentWidget()
                    while outer is not None and outer is not view:
                        if isinstance(outer, QTabWidget):
                            for j in range(outer.count()):
                                page = outer.widget(j)
                                if page is inner or page.isAncestorOf(inner):
                                    outer.setCurrentIndex(j)
                                    break
                            inner = outer
                        outer = outer.parentWidget()
                    return True
        return False

    @staticmethod
    def _matches(rec_or_text, acc: str) -> bool:
        acc_l = acc.lower()
        if hasattr(rec_or_text, "accession_version"):
            keys = {str(getattr(rec_or_text, k, "") or "").lower() for k in ("accession_version", "accession", "id")}
            return acc_l in keys
        text = str(rec_or_text or "").lower()
        return text == acc_l or text.startswith(acc_l + " ") or text.startswith(acc_l + "\t")

    def _select_combo(self, combo: QComboBox, acc: str) -> bool:
        rec = self.win.project.db.get_record(acc)
        for i in range(combo.count()):
            data = combo.itemData(i)
            if (rec is not None and data == rec.id) or self._matches(data, acc) or self._matches(combo.itemText(i), acc):
                if combo.currentIndex() == i:
                    # A silent reload can leave the combo on this item already;
                    # re-announce it so the view loads this record's details.
                    combo.currentIndexChanged.emit(i)
                else:
                    combo.setCurrentIndex(i)
                return True
        return False

    def _select_list(self, lst: QListWidget, accs: List[str]) -> None:
        from PySide6.QtCore import Qt

        lst.clearSelection()
        for i in range(lst.count()):
            item = lst.item(i)
            data = item.data(Qt.ItemDataRole.UserRole)
            if any(self._matches(data, a) or self._matches(item.text(), a) for a in accs):
                item.setSelected(True)
