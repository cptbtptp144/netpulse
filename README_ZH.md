# netpulse

[![CI](https://github.com/cptbtptp144/Module/actions/workflows/ci.yml/badge.svg)](https://github.com/cptbtptp144/Module/actions/workflows/ci.yml) · [English](README.md)

netpulse 2.0.0 是面向终端和 CI 的服务健康检查工具。仅使用 Python 3.9+ 标准库，运行时无需第三方包。并发执行检查，按输入顺序输出结果。

## 快速开始

在仓库根目录运行：

```sh
python3 -m pip install .
netpulse --version
netpulse check dns://127.0.0.1
```

不安装或离线使用：

```sh
PYTHONPATH=src python3 -m netpulse.cli check dns://127.0.0.1
```

## 检查目标

```sh
netpulse check https://example.com/ tcp://example.com:443 dns://example.com
netpulse init -f targets.json
netpulse check -f targets.json --timeout 3 --concurrency 4 --warn-cert-days 30
netpulse check -f targets.json --watch 60 --no-color
```

- **HTTP**：发送 GET 请求，只读取响应头，状态码 200–399 为成功，不跟随重定向。
- **HTTPS**：额外使用系统信任库验证证书链与主机名。剩余完整天数不超过阈值时显示 `WARN`，不计为失败；证书失效或不受信任则失败。
- **TCP**：成功建立连接即通过，不发送应用数据。必须指定端口，如 `tcp://[::1]:8080`。
- **DNS**：系统解析器返回至少一个 IPv4 或 IPv6 地址即通过，包括本地 hosts 记录。

示例输出：

```text
Target           Type  State  ms    Detail
dns://127.0.0.1  DNS   OK     1.20  127.0.0.1
1 checked, 0 failed
```

## 配置与参数

`netpulse init` 默认创建 `targets.json`，不覆盖已有文件。[示例配置](examples/targets.json)：

```json
{
  "targets": [
    {"name": "Website", "target": "https://example.com/", "timeout": 5},
    "tcp://example.com:443",
    "dns://example.com"
  ]
}
```

`targets` 是非空数组。每项可以是 URL 字符串，也可以是含必填 `target`、可选显示名 `name` 和可选超时秒数 `timeout` 的对象。单项超时优先于全局设置。使用 ASCII URL，不允许凭据和片段；报告会包含 URL，不要在查询参数中放入密钥。

| `check` 参数 | 说明 |
| --- | --- |
| `-f, --file PATH` | 读取 JSON，命令行目标追加在文件目标之后 |
| `--format FORMAT` | 默认 `table`；支持 `json`、`markdown`、`prometheus` |
| `--concurrency N` | 最多同时检查的目标数，默认 10 |
| `--timeout SECONDS` | 单次检查超时，默认 5 秒，不含排队时间 |
| `--warn-cert-days N` | TLS 到期预警阈值，默认 14 天 |
| `--watch SECONDS` | 每轮结束后等待指定秒数再检查，Ctrl+C 停止 |
| `--no-color` | 禁用颜色；重定向或设置 `NO_COLOR` 时自动禁用 |

退出码：`0` 全部通过，`1` 至少一项失败，`2` 参数或配置错误，`130` 中断监看。系统解析器超时后后台线程可能仍在运行，使进程延迟退出。

```sh
netpulse check -f targets.json --format json > report.json
netpulse check -f targets.json --format markdown > health.md
netpulse check -f targets.json --format prometheus > health.prom
```

JSON 包含总数 `total`、失败数 `failed` 和明细 `results`，延迟单位为毫秒。Prometheus 文本包含成功状态、耗时（秒）及适用的 HTTP 状态码、证书剩余天数和预警指标。监看模式每轮单独输出一份报告。

[贡献指南](CONTRIBUTING.md) · [更新日志](CHANGELOG.md) · [MIT 许可证](LICENSE) © 2022–2026 cptbtptp144
