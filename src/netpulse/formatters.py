"""Human-readable reports and machine-readable exports."""
import html
import json

from .models import SummaryReport

FORMATS = ('table', 'json', 'markdown', 'prometheus')
_COLUMNS = ('Target', 'Type', 'State', 'ms', 'Detail')


def _rows(report):
    for r in report.results:
        state = 'OK' if r.ok else 'FAIL'
        detail = r.detail
        if r.tls:
            detail += f'; TLS {r.tls.days_remaining}d'
            if r.tls.warning and r.ok:
                state = 'WARN'
        yield (r.target.name or r.target.target, r.target.kind.upper(), state,
               f'{r.latency_ms:.2f}', detail)


def format_table(report: SummaryReport, no_color: bool = False) -> str:
    rows = [_COLUMNS, *_rows(report)]
    widths = [max(map(len, column)) for column in zip(*rows)]
    lines = []
    for row in rows:
        cells = [value.ljust(width) for value, width in zip(row, widths)]
        if not no_color and row != _COLUMNS:
            color = {'OK': 32, 'FAIL': 31, 'WARN': 33}[row[2]]
            cells[2] = f'\033[{color}m{cells[2]}\033[0m'
        lines.append('  '.join(cells).rstrip())
    lines.append(f'{len(report.results)} checked, {report.failed} failed')
    return '\n'.join(lines)


def format_json(report: SummaryReport) -> str:
    return json.dumps(report.to_dict(), indent=2, ensure_ascii=False)


def format_markdown(report: SummaryReport) -> str:
    def escape(text):
        return html.escape(text).replace('\\', '\\\\').replace('|', '\\|').replace('\n', ' ')

    rows = [_COLUMNS, ('---',) * len(_COLUMNS), *_rows(report)]
    return '\n'.join('| ' + ' | '.join(map(escape, row)) + ' |' for row in rows)


def format_prometheus(report: SummaryReport) -> str:
    def escape(text):
        return text.replace('\\', '\\\\').replace('"', '\\"').replace('\n', '\\n')

    metrics = {
        'success': lambda r: int(r.ok),
        'duration_seconds': lambda r: r.latency_ms / 1000,
        'http_status_code': lambda r: r.status_code,
        'tls_days_remaining': lambda r: r.tls.days_remaining if r.tls else None,
        'tls_warning': lambda r: int(r.tls.warning) if r.tls else None,
    }
    lines = []
    for key, sample in metrics.items():
        metric = 'netpulse_' + key
        lines.append(f'# TYPE {metric} gauge')
        for index, result in enumerate(report.results):
            value = sample(result)
            if value is not None:
                t = result.target
                labels = (f'target="{escape(t.target)}",name="{escape(t.name)}",'
                          f'kind="{t.kind}",index="{index}"')
                lines.append(f'{metric}{{{labels}}} {value}')
    return '\n'.join(lines) + '\n'


def format_report(report: SummaryReport, output: str = 'table', no_color: bool = False) -> str:
    if output == 'table':
        return format_table(report, no_color)
    return {'json': format_json, 'markdown': format_markdown,
            'prometheus': format_prometheus}[output](report)
