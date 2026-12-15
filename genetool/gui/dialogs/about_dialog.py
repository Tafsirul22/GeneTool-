"""About GeneTool, Developer Profile, Research Background, and Acknowledgements Dialog.
Styled with the botanical scientific design system.
"""

from __future__ import annotations
from typing import Optional
from PySide6.QtCore import Qt
from PySide6.QtGui import QCursor, QFont
from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QTabWidget,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)
from genetool.core.profile import DeveloperProfile, get_developer_profile
from genetool.gui.theme import themed
from genetool.gui.theme import (
    BRAND_FOREST,
    BRAND_TEAL,
    BRAND_EMERALD,
    BRAND_MINT,
    SURFACE_APP,
    SURFACE_CARD,
    SURFACE_SAGE,
    BORDER_DEFAULT,
    TEXT_PRIMARY,
    TEXT_SECONDARY,
    TEXT_MUTED,
)


class ThirdPartyLicensesDialog(QDialog):
    """Displays open-source license notices for all integrated components."""

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("GeneTool — Third-Party Licenses & Notices")
        self.resize(720, 520)
        self._init_ui()

    def _init_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 16, 20, 16)
        layout.setSpacing(12)

        lbl = QLabel("Open-Source Software Notices & Dependencies")
        themed(lbl, "font-size: {TEXT_MD}; font-weight: {WEIGHT_STRONG}; color: {TEXT_PRIMARY};")
        layout.addWidget(lbl)

        txt = QPlainTextEdit()
        txt.setReadOnly(True)
        themed(txt, """
            background-color: {SURFACE_APP};
            border: 1px solid {BORDER_DEFAULT};
            border-radius: 6px;
            font-family: 'Cascadia Mono', 'Consolas', monospace;
            font-size: {TEXT_XS};
            padding: {SPACE_3};
            color: {TEXT_PRIMARY};
        """)

        notices = [
            "================================================================================",
            "GENETOOL BIOINFORMATICS WORKSTATION — THIRD-PARTY SOFTWARE NOTICES",
            "================================================================================",
            "",
            "1. Python 3.13 (Python Software Foundation)",
            "   License: PSF License Agreement (https://docs.python.org/3/license.html)",
            "   Copyright (c) 2001-2026 Python Software Foundation. All rights reserved.",
            "",
            "2. PySide6 / Qt 6.12 (The Qt Company)",
            "   License: GNU Lesser General Public License (LGPL) v3 / Qt Commercial",
            "   Copyright (C) 2026 The Qt Company Ltd.",
            "",
            "3. Biopython (Biopython Project)",
            "   License: Biopython License Agreement (BSD-like)",
            "   Copyright (c) 1999-2026 Biopython Contributors.",
            "",
            "4. NumPy (NumPy Developers)",
            "   License: BSD 3-Clause 'New' or 'Revised' License",
            "   Copyright (c) 2005-2026, NumPy Developers. All rights reserved.",
            "",
            "5. SciPy (SciPy Developers)",
            "   License: BSD 3-Clause 'New' or 'Revised' License",
            "   Copyright (c) 2001-2026, SciPy Developers. All rights reserved.",
            "",
            "6. SQLite (D. Richard Hipp)",
            "   License: Public Domain (Dedicated to the public domain worldwide)",
            "",
            "7. HTTPX (Encode OSS)",
            "   License: BSD 3-Clause License",
            "   Copyright (c) 2019-2026 Encode OSS Ltd.",
            "",
            "8. defusedxml (Christian Heimes)",
            "   License: Python Software Foundation License",
            "   Copyright (c) Christian Heimes. All rights reserved.",
            "",
            "9. Primer3 (Whitehead Institute / primer3-org)",
            "   License: GNU General Public License (GPL) v2.0",
            "   Copyright (c) 1996,1997,1998,2001,2004,2006,2007,2008,2011,2012",
            "   Whitehead Institute for Biomedical Research, Steve Rozen, Helen Skaletsky,",
            "   Triinu Koressaar, Maido Remm, Andreas Untergasser. All rights reserved.",
            "",
            "10. OLC-Bioinformatics In-Silico PCR (Ottawa Laboratory Fallowfield, CFIA)",
            "    License: MIT License (https://github.com/OLC-Bioinformatics/in_silico_PCR)",
            "    Copyright (c) 2017-2026 Her Majesty the Queen in Right of Canada,",
            "    as represented by the Minister of Agriculture and Agri-Food.",
            "",
            "11. Google DeepMind Science Skills Framework",
            "    License: Apache License 2.0 (http://www.apache.org/licenses/LICENSE-2.0)",
            "    Copyright (c) 2024-2026 Google LLC / DeepMind.",
            "",
            "12. NCBI BLAST+ (National Center for Biotechnology Information)",
            "    License: Public Domain (US Government Work)",
            "    National Library of Medicine, National Institutes of Health.",
            "",
            "13. Exonerate / IPCRESS (Guy St.C. Slater and Ewan Birney)",
            "    License: GNU General Public License (GPL) v2.0",
            "    European Bioinformatics Institute (EMBL-EBI).",
            "================================================================================"
        ]
        txt.setPlainText("\n".join(notices))
        layout.addWidget(txt)

        bbox = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        bbox.rejected.connect(self.reject)
        layout.addWidget(bbox)


class AboutCreditsDialog(QDialog):
    """Dedicated scientific About, Developer Profile, and Credits window."""

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.profile = get_developer_profile()
        self.setWindowTitle(f"About GeneTool — {self.profile.name}")
        self.resize(840, 620)
        themed(self, "background-color: {SURFACE_APP};")
        self._init_ui()

    def _init_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 20, 24, 18)
        layout.setSpacing(14)

        # ====================================================================
        # Header Banner
        # ====================================================================
        header_card = QFrame()
        header_card.setObjectName("aboutHeaderCard")
        themed(header_card, """
            QFrame#aboutHeaderCard {{
                background-color: {SURFACE_CARD};
                border: 1px solid {BORDER_DEFAULT};
                border-radius: 12px;
                padding: {SPACE_4} {SPACE_5};
            }}
            QFrame#aboutHeaderCard QLabel {{
                background: transparent;
                border: none;
            }}
        """)
        h_layout = QHBoxLayout(header_card)
        h_layout.setContentsMargins(0, 0, 0, 0)
        h_layout.setSpacing(14)

        # Logo badge
        logo_lbl = QLabel("")
        logo_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        themed(logo_lbl, """
            background-color: {SELECTION_BG};
            color: {BRAND_TEAL};
            font-size: {TEXT_XL};
            border-radius: 12px;
            min-width: 52px;
            max-width: 52px;
            min-height: 52px;
            max-height: 52px;
        """)
        h_layout.addWidget(logo_lbl)

        # Title & details
        t_box = QVBoxLayout()
        t_box.setSpacing(2)

        title_row = QHBoxLayout()
        title_row.setSpacing(8)
        lbl_app = QLabel("GeneTool — Bioinformatics Workstation")
        themed(lbl_app, "font-size: {TEXT_LG}; font-weight: {WEIGHT_STRONG}; color: {TEXT_PRIMARY};")
        lbl_ver = QLabel(f"v{self.profile.app_version}")
        themed(lbl_ver, """
            background-color: {PRIMARY_FILL};
            color: {TEXT_ON_DARK};
            font-size: {TEXT_XS};
            font-weight: {WEIGHT_STRONG};
            padding: {SPACE_1} {SPACE_2};
            border-radius: 8px;
        """)
        title_row.addWidget(lbl_app)
        title_row.addWidget(lbl_ver)
        title_row.addStretch()
        t_box.addLayout(title_row)

        lbl_lead = QLabel(f"Created by {self.profile.name}  ·  BRAC University School of Life Sciences")
        themed(lbl_lead, "font-size: {TEXT_SM}; font-weight: {WEIGHT_MEDIUM}; color: {BRAND_TEAL};")
        t_box.addWidget(lbl_lead)

        lbl_purp = QLabel(self.profile.app_purpose)
        lbl_purp.setWordWrap(True)
        themed(lbl_purp, "font-size: {TEXT_XS}; color: {TEXT_SECONDARY}; line-height: 1.3;")
        t_box.addWidget(lbl_purp)

        h_layout.addLayout(t_box, stretch=1)
        layout.addWidget(header_card)

        # ====================================================================
        # Tabbed Sections
        # ====================================================================
        tabs = QTabWidget()
        themed(tabs, """
            QTabWidget::pane {{
                border: 1px solid {BORDER_DEFAULT};
                background: {SURFACE_CARD};
                border-radius: 8px;
            }}
            QTabBar::tab {{
                background: {SURFACE_SAGE};
                color: {TEXT_SECONDARY};
                padding: {SPACE_2} {SPACE_4};
                font-weight: {WEIGHT_MEDIUM};
                font-size: {TEXT_SM};
                border-top-left-radius: 6px;
                border-top-right-radius: 6px;
                margin-right: {SPACE_1};
            }}
            QTabBar::tab:selected {{
                background: {SURFACE_CARD};
                color: {TEXT_BRAND};
                border: 1px solid {BORDER_DEFAULT};
                border-bottom: 1px solid {SURFACE_CARD};
            }}
        """)

        # Tab 1: Profile & Education
        tabs.addTab(self._create_profile_tab(), "Developer Profile")

        # Tab 2: Research & Experience
        tabs.addTab(self._create_research_tab(), "Research && Scientific Experience")

        # Tab 3: Innovation & Leadership
        tabs.addTab(self._create_leadership_tab(), "Biotechnology Innovation && Leadership")

        # Tab 4: Skills & Computational Tools
        tabs.addTab(self._create_skills_tab(), "Technical Skills && Workflows")

        # Tab 5: Acknowledgements & Licenses
        tabs.addTab(self._create_credits_tab(), "Acknowledgements && Licenses")

        layout.addWidget(tabs)

        # Bottom Button Bar
        btn_bar = QHBoxLayout()
        btn_licenses = QPushButton("Third-Party Licenses...")
        themed(btn_licenses, """
            QPushButton {{
                background-color: {SURFACE_SAGE};
                color: {BRAND_TEAL};
                border: 1px solid {BORDER_DEFAULT};
                border-radius: 6px;
                padding: {SPACE_2} {SPACE_4};
                font-size: {TEXT_SM};
                font-weight: {WEIGHT_MEDIUM};
            }}
            QPushButton:hover {{
                background-color: {BORDER_SOFT};
            }}
        """)
        btn_licenses.clicked.connect(self._show_licenses)
        btn_bar.addWidget(btn_licenses)
        btn_bar.addStretch()

        btn_close = QPushButton("Close")
        themed(btn_close, """
            QPushButton {{
                background-color: {PRIMARY_FILL};
                color: {TEXT_ON_DARK};
                border-radius: 6px;
                padding: {SPACE_2} {SPACE_5};
                font-size: {TEXT_SM};
                font-weight: {WEIGHT_STRONG};
                min-width: 80px;
            }}
            QPushButton:hover {{
                background-color: {PRIMARY_FILL_HOVER};
            }}
        """)
        btn_close.clicked.connect(self.accept)
        btn_bar.addWidget(btn_close)
        layout.addLayout(btn_bar)

    def _create_profile_tab(self) -> QWidget:
        widget = QWidget()
        layout = QVBoxLayout(widget)
        layout.setContentsMargins(18, 16, 18, 16)
        layout.setSpacing(14)

        # Developer Card
        dev_card = QFrame()
        dev_card.setObjectName("devCard")
        themed(dev_card, """
            QFrame#devCard {{ background-color: {SURFACE_APP}; border: 1px solid {BORDER_DEFAULT}; border-radius: 10px; padding: {SPACE_4} {SPACE_4}; }}
        """)
        d_layout = QVBoxLayout(dev_card)
        d_layout.setSpacing(6)

        lbl_name = QLabel(self.profile.name)
        themed(lbl_name, "font-size: {TEXT_LG}; font-weight: {WEIGHT_STRONG}; color: {TEXT_BRAND};")
        d_layout.addWidget(lbl_name)

        lbl_role = QLabel(self.profile.title)
        themed(lbl_role, "font-size: {TEXT_BASE}; font-weight: {WEIGHT_MEDIUM}; color: {TEXT_PRIMARY}; font-style: italic;")
        d_layout.addWidget(lbl_role)

        lbl_inst = QLabel(f"• Degree: {self.profile.degree}\n"
                          f"• Institution: {self.profile.institution}\n"
                          f"• School: {self.profile.school}\n"
                          f"• Location: {self.profile.location}\n"
                          f"• Expected Graduation: {self.profile.expected_graduation}")
        themed(lbl_inst, "font-size: {TEXT_SM}; color: {TEXT_SECONDARY}; line-height: 1.5; margin-top: {SPACE_1};")
        d_layout.addWidget(lbl_inst)
        layout.addWidget(dev_card)

        # Initiative overview
        info_card = QFrame()
        info_card.setStyleSheet(f"""
            background-color: #F2F8F5;
            border: 1px solid #BCE8D7;
            border-radius: 10px;
            padding: 16px 16px;
        """)
        i_layout = QVBoxLayout(info_card)
        i_layout.setSpacing(6)

        lbl_i_title = QLabel("Undergraduate Biotechnology & Bioinformatics Initiative")
        themed(lbl_i_title, "font-size: {TEXT_BASE}; font-weight: {WEIGHT_STRONG}; color: {BRAND_TEAL};")
        i_layout.addWidget(lbl_i_title)

        lbl_desc = QLabel(
            f"{self.profile.initiative_description}\n\n"
            "GeneTool was designed and architected to bridge desktop sequence exploration, "
            "rigorous coordinate models (0-based half-open internal system), automated translation, "
            "splice-site boundary validation, multi-sequence alignment, and phylogenetic tree reconstruction "
            "into a modern, responsive Windows workstation."
        )
        lbl_desc.setWordWrap(True)
        themed(lbl_desc, "font-size: {TEXT_SM}; color: {TEXT_PRIMARY}; line-height: 1.4;")
        i_layout.addWidget(lbl_desc)
        layout.addWidget(info_card)
        layout.addStretch()
        return widget

    def _create_research_tab(self) -> QWidget:
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)

        content = QWidget()
        layout = QVBoxLayout(content)
        layout.setContentsMargins(18, 16, 18, 16)
        layout.setSpacing(12)

        for item in self.profile.research_items:
            card = QFrame()
            card.setObjectName("card")
            themed(card, """
                QFrame#card {{ background-color: {SURFACE_CARD}; border: 1px solid {BORDER_DEFAULT}; border-radius: 8px; padding: {SPACE_3} {SPACE_4}; }}
            """)
            c_layout = QVBoxLayout(card)
            c_layout.setSpacing(4)

            hdr = QHBoxLayout()
            lbl_org = QLabel(item["organization"])
            themed(lbl_org, "font-size: {TEXT_BASE}; font-weight: {WEIGHT_STRONG}; color: {TEXT_BRAND};")
            lbl_year = QLabel(item["year"])
            themed(lbl_year, "font-size: {TEXT_XS}; font-weight: {WEIGHT_MEDIUM}; color: {TEXT_MUTED};")
            hdr.addWidget(lbl_org)
            hdr.addStretch()
            hdr.addWidget(lbl_year)
            c_layout.addLayout(hdr)

            lbl_role = QLabel(item["role"])
            themed(lbl_role, "font-size: {TEXT_SM}; font-weight: {WEIGHT_MEDIUM}; color: {BRAND_TEAL};")
            c_layout.addWidget(lbl_role)

            lbl_sum = QLabel(item["summary"])
            lbl_sum.setWordWrap(True)
            themed(lbl_sum, "font-size: {TEXT_SM}; color: {TEXT_SECONDARY}; line-height: 1.35; margin-top: {SPACE_1};")
            c_layout.addWidget(lbl_sum)

            layout.addWidget(card)

        layout.addStretch()
        scroll.setWidget(content)
        return scroll

    def _create_leadership_tab(self) -> QWidget:
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)

        content = QWidget()
        layout = QVBoxLayout(content)
        layout.setContentsMargins(18, 16, 18, 16)
        layout.setSpacing(12)

        for item in self.profile.leadership_items:
            card = QFrame()
            card.setObjectName("card")
            themed(card, """
                QFrame#card {{ background-color: {SURFACE_CARD}; border: 1px solid {BORDER_DEFAULT}; border-radius: 8px; padding: {SPACE_3} {SPACE_4}; }}
            """)
            c_layout = QVBoxLayout(card)
            c_layout.setSpacing(4)

            lbl_t = QLabel(item["title"])
            themed(lbl_t, "font-size: {TEXT_BASE}; font-weight: {WEIGHT_STRONG}; color: {BRAND_TEAL};")
            c_layout.addWidget(lbl_t)

            lbl_d = QLabel(item["description"])
            lbl_d.setWordWrap(True)
            themed(lbl_d, "font-size: {TEXT_SM}; color: {TEXT_SECONDARY}; line-height: 1.35;")
            c_layout.addWidget(lbl_d)

            layout.addWidget(card)

        layout.addStretch()
        scroll.setWidget(content)
        return scroll

    def _create_skills_tab(self) -> QWidget:
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)

        content = QWidget()
        layout = QVBoxLayout(content)
        layout.setContentsMargins(18, 16, 18, 16)
        layout.setSpacing(12)

        def make_section(title: str, items: list[str]) -> QFrame:
            card = QFrame()
            card.setObjectName("card")
            themed(card, """
                QFrame#card {{ background-color: {SURFACE_CARD}; border: 1px solid {BORDER_DEFAULT}; border-radius: 8px; padding: {SPACE_3} {SPACE_4}; }}
            """)
            c_layout = QVBoxLayout(card)
            c_layout.setSpacing(6)
            lbl_t = QLabel(title)
            themed(lbl_t, "font-size: {TEXT_BASE}; font-weight: {WEIGHT_STRONG}; color: {TEXT_BRAND};")
            c_layout.addWidget(lbl_t)

            bullets = "\n".join(f"•  {it}" for it in items)
            lbl_items = QLabel(bullets)
            themed(lbl_items, "font-size: {TEXT_SM}; color: {TEXT_PRIMARY}; line-height: 1.45;")
            c_layout.addWidget(lbl_items)
            return card

        layout.addWidget(make_section("Programming & Scientific Data Analysis", self.profile.programming_skills))
        layout.addWidget(make_section("Biological Data Resources", self.profile.biological_resources))
        layout.addWidget(make_section("Bioinformatics Workflows", self.profile.bioinformatics_workflows))
        layout.addWidget(make_section("Laboratory Techniques & Experimental Biotechnology", self.profile.laboratory_techniques))

        layout.addStretch()
        scroll.setWidget(content)
        return scroll

    def _create_credits_tab(self) -> QWidget:
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)

        content = QWidget()
        layout = QVBoxLayout(content)
        layout.setContentsMargins(18, 16, 18, 16)
        layout.setSpacing(14)

        # Verbatim Development Credit Box
        credit_card = QFrame()
        credit_card.setStyleSheet(f"""
            background-color: #F4F9F6;
            border: 1px solid #BCE8D7;
            border-radius: 10px;
            padding: 16px;
        """)
        c_layout = QVBoxLayout(credit_card)
        c_layout.setSpacing(8)

        lbl_author = QLabel(f"Created by {self.profile.name}")
        themed(lbl_author, "font-size: {TEXT_MD}; font-weight: {WEIGHT_STRONG}; color: {TEXT_BRAND};")
        c_layout.addWidget(lbl_author)

        lbl_lead_note = QLabel(self.profile.initiative_description)
        themed(lbl_lead_note, "font-size: {TEXT_SM}; font-style: italic; color: {TEXT_SECONDARY};")
        c_layout.addWidget(lbl_lead_note)

        # Verbatim acknowledgement box
        v_box = QFrame()
        v_box.setObjectName("vBox")
        themed(v_box, """
            QFrame#vBox {{ background-color: {SURFACE_CARD}; border-left: 4px solid {BRAND_TEAL}; border-radius: 4px; padding: {SPACE_3} {SPACE_4}; }}
        """)
        v_layout = QVBoxLayout(v_box)
        v_layout.setSpacing(4)

        lbl_v = QLabel(f'"{self.profile.verbatim_acknowledgement}"')
        themed(lbl_v, "font-size: {TEXT_BASE}; font-weight: {WEIGHT_STRONG}; color: {TEXT_BRAND};")
        v_layout.addWidget(lbl_v)

        lbl_v_note = QLabel(f'"{self.profile.verbatim_note}"')
        lbl_v_note.setWordWrap(True)
        themed(lbl_v_note, "font-size: {TEXT_XS}; color: {TEXT_SECONDARY}; line-height: 1.35;")
        v_layout.addWidget(lbl_v_note)
        c_layout.addWidget(v_box)

        layout.addWidget(credit_card)

        # Technology Credits Table
        lbl_t_title = QLabel("Application Technologies & Runtime Dependencies")
        themed(lbl_t_title, "font-size: {TEXT_BASE}; font-weight: {WEIGHT_STRONG}; color: {TEXT_PRIMARY};")
        layout.addWidget(lbl_t_title)

        table = QTableWidget()
        table.setColumnCount(3)
        table.setHorizontalHeaderLabels(["Component", "License", "Workstation Role"])
        table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        table.setRowCount(len(self.profile.tech_credits))
        table.verticalHeader().setDefaultSectionSize(28)
        table.setAlternatingRowColors(True)

        for row, tc in enumerate(self.profile.tech_credits):
            table.setItem(row, 0, QTableWidgetItem(tc["name"]))
            table.setItem(row, 1, QTableWidgetItem(tc["license"]))
            table.setItem(row, 2, QTableWidgetItem(tc["role"]))

        table.setMinimumHeight(180)
        layout.addWidget(table)

        layout.addStretch()
        scroll.setWidget(content)
        return scroll

    def _show_licenses(self) -> None:
        dlg = ThirdPartyLicensesDialog(self)
        dlg.exec()
