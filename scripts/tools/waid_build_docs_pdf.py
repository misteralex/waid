#!/usr/bin/env python3

"""
@file waid_build_docs_pdf.py
@brief Package root README and modular documentation into a unified, styled PDF manual
       with native LaTeX-to-MathML rendering support for WeasyPrint.
@author AF
@date 2026
"""

import os
import sys
from pathlib import Path
os.environ["WAID_LOG_PREFIX"] = "ops_build_docs_pdf"
from config.boot import (
    WaidBoot,
    WError,
    WaidExit,
)
import re
import markdown2
from weasyprint import HTML
from loguru import logger
import latex2mathml.converter

# 1. Define chapter order: start from root README, then proceed with docs/ files
ROOT_DOCS = [
    "README.md"
]

DOCS_ORDER = [
    "architecture.md",
    "pipeline_usage_reference.md",
    "waid_dbt_models.md",
    "waid_tensors_overview.md",
    "testing_and_requirements.md",
    "waid_cs_hardware_physics_guardrails.md",
    "waid_case_study_integrating_solar_radiation.md",
    "waid_case_study_retroactive_execution.md",
    "waid_case_study_temporal_phase.md",
]

# 2. Custom CSS styling for an elegant technical layout including MathML support
CUSTOM_CSS = """
@page {
    size: A4;
    margin: 20mm 15mm 20mm 15mm;
    @bottom-right {
        content: counter(page);
        font-family: sans-serif;
        font-size: 9pt;
        color: #666;
    }
    @bottom-left {
        content: "WAID - Complete Technical Documentation";
        font-family: sans-serif;
        font-size: 9pt;
        color: #666;
    }
}

body {
    font-family: "Helvetica Neue", Helvetica, Arial, sans-serif;
    font-size: 10.5pt;
    line-height: 1.6;
    color: #24292e;
}

/* Cover and Title Page */
.cover-page {
    page-break-after: always;
    display: flex;
    flex-direction: column;
    justify-content: center;
    height: 100%;
    padding-top: 80px;
}

.cover-title {
    font-size: 28pt;
    font-weight: bold;
    color: #0366d6;
    margin-bottom: 10px;
    border-bottom: 3px solid #0366d6;
    padding-bottom: 15px;
}

.cover-subtitle {
    font-size: 14pt;
    color: #586069;
    margin-bottom: 40px;
}

/* Chapter breaks */
.chapter-break {
    page-break-before: always;
}

/* Headings and Code Formatting */
h1 {
    font-size: 20pt;
    color: #1b1f23;
    border-bottom: 1px solid #eaecef;
    padding-bottom: 0.3em;
    margin-top: 1.5em;
}

h2 {
    font-size: 15pt;
    color: #24292e;
    border-bottom: 1px solid #eaecef;
    padding-bottom: 0.2em;
    margin-top: 1.2em;
}

h3 {
    font-size: 12pt;
    color: #24292e;
}

pre, code {
    font-family: "Courier New", Courier, monospace;
    background-color: #f6f8fa;
    border-radius: 3px;
}

code {
    padding: 0.2em 0.4em;
    font-size: 85%;
}

pre {
    padding: 12px;
    overflow: auto;
    font-size: 8.5pt;
    line-height: 1.45;
    border: 1px solid #e1e4e8;
}

blockquote {
    margin: 0;
    padding: 0 1em;
    color: #6a737d;
    border-left: 0.25em solid #dfe2e5;
}

table {
    border-collapse: collapse;
    width: 100%;
    margin-bottom: 16px;
}

table th, table td {
    padding: 6px 13px;
    border: 1px solid #dfe2e5;
}

table tr:nth-child(2n) {
    background-color: #f6f8fa;
}

img {
    max-width: 100%;
    height: auto;
    display: block;
    margin: 15px auto;
}

/* MathML formatting styling for WeasyPrint */
math {
    font-family: "Latin Modern Math", Cambria Math, DejaVu Math TeX Gyre, serif;
}
div.math-block {
    text-align: center;
    margin: 15px 0;
    overflow-x: auto;
}
"""

def convert_latex_to_mathml(content: str) -> str:
    """
    @brief Pre-processes markdown content to convert LaTeX math blocks and inline formulas
           into MathML tags so WeasyPrint can render them natively.
    @param content Raw markdown string.
    @return Processed markdown/HTML string with MathML elements.
    """
    # 1. Convert block math: $$ ... $$
    def replace_block_math(match):
        latex_code = match.group(1).strip()
        try:
            # Removed the unexpected 'disp' argument
            mathml = latex2mathml.converter.convert(latex_code)
            return f'<div class="math-block">{mathml}</div>'
        except Exception as e:
            logger.warning(f"Failed to convert block LaTeX '{latex_code}': {e}")
            return match.group(0)

    content = re.sub(r'\$\$(.*?)\$\$', replace_block_math, content, flags=re.DOTALL)

    # 2. Convert inline math: $ ... $ (ensuring we don't match currency or single spacing)
    def replace_inline_math(match):
        latex_code = match.group(1).strip()
        try:
            # Removed the unexpected 'disp' argument
            mathml = latex2mathml.converter.convert(latex_code)
            return mathml
        except Exception as e:
            return match.group(0)

    content = re.sub(r'(?<!\$)\$(?!\s)(.*?)(?<!\s)\$(?!\$)', replace_inline_math, content)

    return content


def generate_pdf_manual(env: WaidBoot) -> None:
    """
    @brief Reads root README and markdown files from docs/ in order, converts LaTeX to MathML,
           parses Markdown to HTML, applies custom CSS, and generates a unified PDF document.
    @param env: The boot configuration and runtime environment context.
    @return: None
    """
    output_pdf = env.docs_dir / "waid_technical_manual.pdf"
    html_parts = []
    
    # 1. Build Cover Page HTML
    cover_html = """
    <div class="cover-page">
        <div class="cover-title">WAID Architecture & Technical Manual</div>
        <div class="cover-subtitle">Consolidated Project Documentation, README & Case Studies</div>
    </div>
    """
    html_parts.append(cover_html)

    # Complete list of files to aggregate (root README first, then docs folder contents)
    all_files = [(env.waid_source_dir, f) for f in ROOT_DOCS] + [(env.docs_dir, f) for f in DOCS_ORDER]
    logger.debug(f"all_files: {all_files}")
    
    chapter_counter = 0
    for base_path, filename in all_files:
        filepath = (base_path / filename).resolve() if not filename.startswith("../") else (env.waid_source_dir / filename).resolve()
        
        if not filepath.exists():
            logger.warning(f"File missing: {filepath}, skipping...")
            continue
            
        logger.info(f"Processing: {filepath.relative_to(env.waid_source_dir)}")
        content = filepath.read_text(encoding="utf-8")
        
        # Pre-process LaTeX equations into MathML for native PDF rendering
        content = convert_latex_to_mathml(content)
        
        # Fix relative image paths to point correctly to absolute file URIs
        file_parent = filepath.parent
        content = re.sub(
            r'!\[(.*?)\]\((.*?)\)',
            lambda m: f'![{m.group(1)}]({(file_parent / m.group(2)).resolve().as_uri()})',
            content
        )

        # Convert Markdown content to HTML
        html_content = markdown2.markdown(
            content,
            extras=["fenced-code-blocks", "tables", "header-ids", "code-friendly"]
        )
        
        # Add page break between chapters (excluding cover page)
        chapter_class = "chapter-break" if chapter_counter > 0 else ""
        html_parts.append(f'<div class="{chapter_class}">{html_content}</div>')
        chapter_counter += 1

    # 2. Assemble final HTML document structure
    full_html = f"""
    <!DOCTYPE html>
    <html>
    <head>
        <meta charset="utf-8">
        <title>WAID Technical Manual</title>
        <style>{CUSTOM_CSS}</style>
    </head>
    <body>
        {"".join(html_parts)}
    </body>
    </html>
    """

    # 3. Render PDF via WeasyPrint
    logger.info(f"Rendering PDF to {output_pdf}...")
    HTML(string=full_html, base_url=str(env.waid_source_dir)).write_pdf(output_pdf)
    
    if Path(output_pdf).exists():
        logger.success(f"PDF generated successfully: {output_pdf}")
    else:
        logger.error(f"The PDF documents have not been generated. Missing ({output_pdf})")
        
        
def main() -> int:
    """
    @brief Main execution entry point for environment management.
    @return Process exit code integer.
    """
    try:
        env = WaidBoot()
        generate_pdf_manual(env)

    except WError as e:
        logger.error(e)
        return e.code

    except Exception:
        logger.exception("Unexpected error while validating environments")
        return WaidExit.INTERNAL_ERROR

    return WaidExit.SUCCESS

if __name__ == "__main__":
    sys.exit(main())