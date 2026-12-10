"""Command-line interface for the Insurance Analytics ETL pipeline."""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Sequence
from dataclasses import asdict
from pathlib import Path

from etl.accounting import run_accounting_validation
from etl.catalog import generate_ses_catalog
from etl.config import (
    CATALOG_CSV_PATH,
    CATALOG_MD_PATH,
    DUCKDB_PATH,
    EXPORTS_DIR,
    PARQUET_DIR,
    RAW_EXTRACT_DIR,
    RAW_ZIP_PATH,
    SUSEP_BASE_COMPLETA_URL,
)
from etl.download import download_base_completa, extract_base_completa
from etl.ingest import ingest_bronze_layer
from etl.models import build_gold_models


def _cmd_download(args: argparse.Namespace) -> int:
    manifest = download_base_completa(
        url=args.url,
        target_path=Path(args.output),
        local_fallback=Path(args.local_fallback) if args.local_fallback else None,
        force=args.force,
    )
    if not args.no_extract:
        files = extract_base_completa(
            zip_path=Path(args.output),
            extract_dir=Path(args.extract_dir),
            force=args.force,
        )
        print(f"[download] Extracted {len(files)} files into {args.extract_dir}")
    print(json.dumps(asdict(manifest), indent=2, ensure_ascii=False))
    return 0


def _cmd_catalog(args: argparse.Namespace) -> int:
    campos_path = Path(args.extract_dir) / "Ses_campos.csv"
    summary = generate_ses_catalog(
        campos_csv_path=campos_path,
        output_csv_path=Path(args.csv_out),
        output_md_path=Path(args.md_out),
    )
    print(
        json.dumps(
            {
                "total_rows": summary.total_rows,
                "counts_by_quadro": summary.counts_by_quadro,
                "active_counts_by_quadro": summary.active_counts_by_quadro,
                "csv_path": str(summary.csv_path),
                "md_path": str(summary.md_path),
            },
            indent=2,
            ensure_ascii=False,
        )
    )
    return 0


def _cmd_ingest(args: argparse.Namespace) -> int:
    results = ingest_bronze_layer(
        extract_dir=Path(args.extract_dir),
        db_path=Path(args.db_path),
        parquet_dir=Path(args.parquet_dir),
        export_parquet=not args.no_parquet,
    )
    print(
        json.dumps(
            {
                "tables_ingested": len(results),
                "total_rows": sum(r.row_count for r in results),
                "db_path": str(args.db_path),
            },
            indent=2,
            ensure_ascii=False,
        )
    )
    return 0


def _cmd_models(args: argparse.Namespace) -> int:
    summary = build_gold_models(
        db_path=Path(args.db_path),
        parquet_dir=Path(args.parquet_dir),
        export_parquet=not args.no_parquet,
    )
    print(json.dumps(asdict(summary), indent=2, ensure_ascii=False))
    return 0


def _cmd_validate(args: argparse.Namespace) -> int:
    if getattr(args, "susep", False):
        import sys

        sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
        from dashboard.server import ReadOnlyWarehouse
        from dashboard.susep_gate import format_gate, run_susep_gate

        wh = ReadOnlyWarehouse(db_path=Path(args.db_path))
        try:
            result = run_susep_gate(wh)
        finally:
            wh.close()
        print(format_gate(result))
        return 0 if result["all_ok"] else 1
    report = run_accounting_validation(
        db_path=Path(args.db_path),
        tolerance=args.tolerance,
    )
    print(json.dumps(asdict(report), indent=2, ensure_ascii=False))
    return 0


def _cmd_groups(args: argparse.Namespace) -> int:
    from etl.groups import run_groups_pipeline

    result = run_groups_pipeline(
        db_path=Path(args.db_path),
        enrich_cnpj=not args.no_enrich_cnpj,
        max_api_lookups=args.max_api_lookups,
    )
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0


def _cmd_export(args: argparse.Namespace) -> int:
    from etl.exports import run_exports_pipeline

    result = run_exports_pipeline(
        db_path=Path(args.db_path),
        exports_dir=Path(args.exports_dir),
        top_n=args.top_n,
    )
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0


def _cmd_serve(args: argparse.Namespace) -> int:
    project_root = str(Path(__file__).resolve().parents[1])
    if project_root not in sys.path:
        sys.path.insert(0, project_root)
    from dashboard.server import run_server

    return run_server(
        host=args.host,
        port=args.port,
        db_path=Path(args.db_path),
    )


def _cmd_linkedin(args: argparse.Namespace) -> int:
    from etl.social import build_linkedin_kit

    result = build_linkedin_kit(
        period=args.periodo,
        output_dir=Path(args.saida),
        db_path=Path(args.db_path),
        signature=args.assinatura,
        include_ranking=args.incluir_ranking,
        render=not args.sem_imagens,
        site_dir=Path(args.do_site) if args.do_site else None,
        compact=not args.completo,
    )
    print(json.dumps(result, indent=2, ensure_ascii=False))
    if result["unknown_placeholders"]:
        print("[linkedin] Campos desconhecidos no modelo:", result["unknown_placeholders"])
    conf = result.get("conferencia") or {}
    if conf.get("divergencias"):
        print(f"[linkedin] ATENÇÃO: {conf['divergencias']} número(s) divergem da SUSEP. "
              f"Veja {conf['path']}")
    elif conf.get("sem_referencia"):
        print(f"[linkedin] Conferência incompleta: {conf['sem_referencia']} número(s) sem "
              f"referência da SUSEP. Veja {conf['path']}")
    if result["author_slot_present"]:
        print("[linkedin] Lembrete: preencha ou apague o trecho [SUA LEITURA] no post.md")
    return 0


def _cmd_site(args: argparse.Namespace) -> int:
    from etl.static_site import build_public_site, refresh_pages

    if args.so_pagina:
        site = refresh_pages(Path(args.saida) if args.saida else None)
        print(f"[site] página atualizada em {site}, números mantidos")
        return 0
    periods = [p.strip() for p in args.periodos.split(",") if p.strip()] if args.periodos else None
    report = build_public_site(
        output_dir=Path(args.saida) if args.saida else None,
        db_path=Path(args.db_path),
        decembers=args.dezembros,
        periods=periods,
        include_entities=not args.sem_companhias,
    )
    print(
        f"[site] pronto em {report.output_dir}: {report.files} arquivos, "
        f"{report.gz_bytes / 1e6:.1f} MB de dados, {report.seconds / 60:.1f} min"
    )
    if report.missing:
        print(f"[site] {len(report.missing)} recortes sem dados (detalhes em build.json)")
    print("[site] Para ver antes de publicar: insurance-analytics site-preview")
    return 0


def _cmd_site_preview(args: argparse.Namespace) -> int:
    import functools
    import http.server

    from etl.static_site import default_site_dir

    root = Path(args.pasta) if args.pasta else default_site_dir()
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(root))
    with http.server.ThreadingHTTPServer(("127.0.0.1", args.port), handler) as httpd:
        print(f"[site] versão pública em http://127.0.0.1:{args.port} (Ctrl+C para parar)")
        try:
            httpd.serve_forever()
        except KeyboardInterrupt:
            pass
    return 0


def _cmd_site_publish(args: argparse.Namespace) -> int:
    from etl.static_site import publish_site

    publish_site(site_dir=Path(args.pasta) if args.pasta else None)
    return 0


def _cmd_all(args: argparse.Namespace) -> int:
    _cmd_download(args)
    _cmd_catalog(args)
    _cmd_ingest(args)
    _cmd_models(args)
    _cmd_validate(args)
    _cmd_groups(args)
    _cmd_export(args)
    return 0


def _cmd_check_susep(args: argparse.Namespace) -> int:
    from etl.susep_check import main_check

    return main_check(args.zip)


def build_parser() -> argparse.ArgumentParser:
    """Create the root CLI argument parser with all pipeline subcommands."""
    parser = argparse.ArgumentParser(
        prog="insurance-analytics",
        description="SUSEP/SES Insurance Analytics ETL pipeline (DuckDB + Parquet)",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    # download
    p_dl = sub.add_parser("download", help="Download and extract SUSEP BaseCompleta.zip")
    p_dl.add_argument("--url", default=SUSEP_BASE_COMPLETA_URL)
    p_dl.add_argument("--output", default=str(RAW_ZIP_PATH))
    p_dl.add_argument("--extract-dir", default=str(RAW_EXTRACT_DIR))
    p_dl.add_argument("--local-fallback", default=None)
    p_dl.add_argument("--force", action="store_true")
    p_dl.add_argument("--no-extract", action="store_true")
    p_dl.set_defaults(func=_cmd_download)

    # catalog
    p_cat = sub.add_parser("catalog", help="Generate official account catalog from Ses_campos.csv")
    p_cat.add_argument("--extract-dir", default=str(RAW_EXTRACT_DIR))
    p_cat.add_argument("--csv-out", default=str(CATALOG_CSV_PATH))
    p_cat.add_argument("--md-out", default=str(CATALOG_MD_PATH))
    p_cat.set_defaults(func=_cmd_catalog)

    # ingest
    p_ing = sub.add_parser("ingest", help="Ingest all SUSEP CSVs into DuckDB Bronze + Parquet")
    p_ing.add_argument("--extract-dir", default=str(RAW_EXTRACT_DIR))
    p_ing.add_argument("--db-path", default=str(DUCKDB_PATH))
    p_ing.add_argument("--parquet-dir", default=str(PARQUET_DIR))
    p_ing.add_argument("--no-parquet", action="store_true")
    p_ing.set_defaults(func=_cmd_ingest)

    # models
    p_mod = sub.add_parser("models", help="Build Gold analytical models in DuckDB + Parquet")
    p_mod.add_argument("--db-path", default=str(DUCKDB_PATH))
    p_mod.add_argument("--parquet-dir", default=str(PARQUET_DIR))
    p_mod.add_argument("--no-parquet", action="store_true")
    p_mod.set_defaults(func=_cmd_models)

    # validate
    p_val = sub.add_parser("validate", help="Run accounting identity and solvency validations")
    p_val.add_argument("--db-path", default=str(DUCKDB_PATH))
    p_val.add_argument("--tolerance", type=float, default=1.0)
    p_val.add_argument(
        "--susep",
        action="store_true",
        help="Placar contra o Painel de Inteligência e o Boletim da SUSEP (2025 e 2026)",
    )
    p_val.set_defaults(func=_cmd_validate)

    # groups
    p_grp = sub.add_parser("groups", help="Run economic groups resolution engine")
    p_grp.add_argument("--db-path", default=str(DUCKDB_PATH))
    p_grp.add_argument("--no-enrich-cnpj", action="store_true")
    p_grp.add_argument("--max-api-lookups", type=int, default=25)
    p_grp.set_defaults(func=_cmd_groups)

    # export
    p_exp = sub.add_parser("export", help="Generate lightweight JSON exports for dashboards")
    p_exp.add_argument("--db-path", default=str(DUCKDB_PATH))
    p_exp.add_argument("--exports-dir", default=str(EXPORTS_DIR))
    p_exp.add_argument("--top-n", type=int, default=50)
    p_exp.set_defaults(func=_cmd_export)

    # serve
    p_srv = sub.add_parser(
        "serve",
        help="Start read-only analytical API and static dashboard server",
    )
    p_srv.add_argument("--host", default="127.0.0.1")
    p_srv.add_argument("--port", type=int, default=8795)
    p_srv.add_argument("--db-path", default=str(DUCKDB_PATH))
    p_srv.set_defaults(func=_cmd_serve)

    # linkedin
    from etl.social import DEFAULT_OUTPUT_DIR

    p_li = sub.add_parser(
        "linkedin",
        help="Gera o kit mensal do LinkedIn (texto, cards PNG e carrossel PDF)",
    )
    p_li.add_argument("--periodo", default=None, help="Competência AAAA-MM. Padrão: a mais recente")
    p_li.add_argument("--saida", default=str(DEFAULT_OUTPUT_DIR))
    p_li.add_argument("--db-path", default=str(DUCKDB_PATH))
    p_li.add_argument("--assinatura", default="Insurance Analytics - Brasil · Gabriel Cardoso Saviolli")
    p_li.add_argument("--sem-ranking", dest="incluir_ranking", action="store_false",
                      help="Tira o card do ranking (quadro 01 do Summary)")
    p_li.add_argument("--sem-imagens", action="store_true",
                      help="Gera só texto e HTML, sem abrir o navegador para criar PNG e PDF")
    p_li.add_argument("--do-site", default=None,
                      help="Lê os números do site público gerado (pasta com build.json e data/), "
                           "sem precisar do DuckDB. Ex.: site_publico ou um clone do gh-pages")
    p_li.add_argument("--completo", action="store_true",
                      help="Carrossel completo na ordem do Summary (padrão: 5 cards, overview e 4 rankings)")
    p_li.set_defaults(func=_cmd_linkedin)

    # site (public static version)
    p_site = sub.add_parser(
        "site",
        help="Gera a versão pública do painel (site estático, sem servidor)",
    )
    p_site.add_argument("--saida", default=None, help="Pasta de saída. Padrão: site_publico/")
    p_site.add_argument("--db-path", default=str(DUCKDB_PATH))
    p_site.add_argument("--dezembros", type=int, default=5,
                        help="Quantos fechamentos de dezembro entram (além do mês e do junho mais recentes)")
    p_site.add_argument("--periodos", default=None,
                        help="Lista própria de competências, ex.: 2026-09,2025-12")
    p_site.add_argument("--sem-companhias", action="store_true",
                        help="Não gera as fichas de cada companhia (site bem menor)")
    p_site.add_argument("--so-pagina", action="store_true",
                        help="Atualiza só o visual (botões, estilos), sem recalcular os números")
    p_site.set_defaults(func=_cmd_site)

    p_prev = sub.add_parser("site-preview", help="Abre a versão pública no navegador local")
    p_prev.add_argument("--pasta", default=None)
    p_prev.add_argument("--port", type=int, default=8796)
    p_prev.set_defaults(func=_cmd_site_preview)

    p_pub = sub.add_parser(
        "site-publish",
        help="Envia a versão pública para o GitHub Pages (ramo gh-pages, substituído a cada vez)",
    )
    p_pub.add_argument("--pasta", default=None)
    p_pub.set_defaults(func=_cmd_site_publish)

    # check-susep
    p_chk = sub.add_parser(
        "check-susep",
        help="Verifica se a SUSEP publicou competência nova (saída 10 = mês novo)",
    )
    p_chk.add_argument("--zip", default=str(RAW_ZIP_PATH))
    p_chk.set_defaults(func=_cmd_check_susep)

    # all
    p_all = sub.add_parser("all", help="Run full end-to-end ETL pipeline")
    p_all.add_argument("--url", default=SUSEP_BASE_COMPLETA_URL)
    p_all.add_argument("--output", default=str(RAW_ZIP_PATH))
    p_all.add_argument("--extract-dir", default=str(RAW_EXTRACT_DIR))
    p_all.add_argument("--local-fallback", default=None)
    p_all.add_argument("--force", action="store_true")
    p_all.add_argument("--no-extract", action="store_true")
    p_all.add_argument("--csv-out", default=str(CATALOG_CSV_PATH))
    p_all.add_argument("--md-out", default=str(CATALOG_MD_PATH))
    p_all.add_argument("--db-path", default=str(DUCKDB_PATH))
    p_all.add_argument("--parquet-dir", default=str(PARQUET_DIR))
    p_all.add_argument("--no-parquet", action="store_true")
    p_all.add_argument("--tolerance", type=float, default=1.0)
    p_all.add_argument("--no-enrich-cnpj", action="store_true")
    p_all.add_argument("--max-api-lookups", type=int, default=25)
    p_all.add_argument("--exports-dir", default=str(EXPORTS_DIR))
    p_all.add_argument("--top-n", type=int, default=50)
    p_all.set_defaults(func=_cmd_all)

    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """CLI entry point."""
    parser = build_parser()
    args = parser.parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    sys.exit(main())
