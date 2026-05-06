"""
result_formatter.py
Formateo y presentación de resultados SPARQL en consola (rich/tabulate).
"""

import csv
import io

try:
    from rich.console import Console
    from rich.table import Table
    from rich.syntax import Syntax
    from rich.panel import Panel
    from rich import box
    RICH_AVAILABLE = True
    console = Console()
except ImportError:
    RICH_AVAILABLE = False
    console = None

try:
    from tabulate import tabulate
    TABULATE_AVAILABLE = True
except ImportError:
    TABULATE_AVAILABLE = False


# ─────────────────────────────────────────────────────────────────────────────
# Presentación de consulta generada
# ─────────────────────────────────────────────────────────────────────────────

def print_query(query: str, endpoint: str = "dbpedia"):
    if RICH_AVAILABLE:
        syntax = Syntax(query, "sparql", theme="monokai", line_numbers=True)
        console.print(
            Panel(syntax, title=f"[bold cyan]Consulta SPARQL → {endpoint.upper()}[/bold cyan]",
                  border_style="cyan")
        )
    else:
        print(f"\n{'='*60}")
        print(f"  Consulta SPARQL → {endpoint.upper()}")
        print(f"{'='*60}")
        print(query)
        print(f"{'='*60}\n")


# ─────────────────────────────────────────────────────────────────────────────
# Presentación de resultados
# ─────────────────────────────────────────────────────────────────────────────

def print_results(result: dict):
    if not result["success"]:
        if RICH_AVAILABLE:
            console.print(f"[bold red]❌ Error:[/bold red] {result['error']}")
        else:
            print(f"\n❌ Error: {result['error']}")
        return

    rows = result["results"]
    columns = result["columns"]
    elapsed = result["elapsed"]
    n = len(rows)

    if RICH_AVAILABLE:
        if n == 0:
            console.print("[yellow]⚠️  La consulta devolvió 0 resultados.[/yellow]")
        else:
            table = Table(
                show_header=True,
                header_style="bold magenta",
                box=box.ROUNDED,
                title=f"[green]{n} resultado(s) — {elapsed}s[/green]",
            )
            for col in columns:
                table.add_column(col, overflow="fold", max_width=60)
            for row in rows:
                table.add_row(*[row.get(c, "") for c in columns])
            console.print(table)
    else:
        if n == 0:
            print("⚠️  La consulta devolvió 0 resultados.")
            return
        if TABULATE_AVAILABLE:
            data = [[row.get(c, "") for c in columns] for row in rows]
            print(f"\n{n} resultado(s) en {elapsed}s\n")
            print(tabulate(data, headers=columns, tablefmt="rounded_outline"))
        else:
            print(f"\n{n} resultado(s) en {elapsed}s")
            print("\t".join(columns))
            for row in rows:
                print("\t".join(row.get(c, "") for c in columns))


def print_validation_warning(warnings: list):
    if not warnings:
        return
    if RICH_AVAILABLE:
        for w in warnings:
            console.print(f"[yellow]⚠️  {w}[/yellow]")
    else:
        for w in warnings:
            print(f"⚠️  {w}")


def print_success(msg: str):
    if RICH_AVAILABLE:
        console.print(f"[bold green]✅ {msg}[/bold green]")
    else:
        print(f"✅ {msg}")


def print_error(msg: str):
    if RICH_AVAILABLE:
        console.print(f"[bold red]❌ {msg}[/bold red]")
    else:
        print(f"❌ {msg}")


def print_info(msg: str):
    if RICH_AVAILABLE:
        console.print(f"[cyan]ℹ️  {msg}[/cyan]")
    else:
        print(f"ℹ️  {msg}")


# ─────────────────────────────────────────────────────────────────────────────
# Exportación CSV
# ─────────────────────────────────────────────────────────────────────────────

def results_to_csv(result: dict) -> str:
    """Convierte los resultados a una cadena CSV."""
    if not result["success"] or not result["results"]:
        return ""
    output = io.StringIO()
    writer = csv.DictWriter(output, fieldnames=result["columns"])
    writer.writeheader()
    writer.writerows(result["results"])
    return output.getvalue()


def results_to_markdown_table(result: dict) -> str:
    """Convierte los resultados a tabla Markdown (para Streamlit)."""
    if not result["success"] or not result["results"]:
        return ""
    cols = result["columns"]
    rows = result["results"]
    header = "| " + " | ".join(cols) + " |"
    separator = "| " + " | ".join(["---"] * len(cols)) + " |"
    lines = [header, separator]
    for row in rows:
        lines.append("| " + " | ".join(str(row.get(c, "")) for c in cols) + " |")
    return "\n".join(lines)
