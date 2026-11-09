# 独立前端、固定后端与连接切换

ClusterLens 保留默认的前后端一体部署，也可把前端导出为静态站点。独立前端不运行 Python、Node.js、数据库或代理；用户浏览器直接访问所选中心的只读 API。节点上报程序及其协议、中心数据库、服务名称和部署路径不变。

## 三种模式

| 模式 | 公开配置 | 用户操作 |
| --- | --- | --- |
| 原有一体部署 | 内置 `/clusterlens-config.json` 返回默认同源配置 | 输入 viewer token；原有登录和收藏继续有效 |
| 独立前端，固定后端 | `apiBaseUrl` 指向中心，`allowBackendSwitch: false` | 输入该中心的 token；地址不能从界面或已保存选择中覆盖 |
| 独立前端，可切换 | `allowBackendSwitch: true`，建议配 `allowedBackendUrls` | 输入地址和对应 token，或使用已保存连接的登录 |

每个页面只显示一个中心，不聚合多个中心的数据。前端的品牌属于静态站点自身，不随中心切换。

## 1. 准备已构建的前端

开发依赖获取依旧是显式操作（见根 README / Justfile）。依赖已准备好后：

```bash
npm --prefix frontend run build
```

后续导出只读取带 SHA-256 收据的构建产物，不执行 npm、不下载依赖，也不读取运行中的中心配置、viewer-token 文件或数据库。运行导出工具需要已准备的应用工具 Python 环境；静态托管机器不需要它。

创建 **公开的** `frontend-site.json`，例如固定后端：

```json
{
  "version": 1,
  "apiBaseUrl": "https://api-a.example.com",
  "allowBackendSwitch": false,
  "allowedBackendUrls": []
}
```

允许在一组中心间切换：

```json
{
  "version": 1,
  "apiBaseUrl": "https://api-a.example.com",
  "allowBackendSwitch": true,
  "allowedBackendUrls": [
    "https://api-a.example.com",
    "https://api-b.example.com"
  ]
}
```

- `apiBaseUrl: ""` 表示页面同源，适合保留原部署或同源反向代理。
- 地址必须是 HTTP(S) **origin**，例如 `https://api.example.com:8443`。可有末尾 `/`，但不支持 `/monitor` 等路径前缀、userinfo、查询参数、fragment、模糊的 IPv4 简写或通配符。
- `allowedBackendUrls` 最多 32 项；非空时默认后端也必须在其中。
- 允许切换且白名单为空表示允许任意 HTTP(S) 后端。这会扩大 CSP 的连接范围，只适合明确接受该风险的可信部署；通常应使用白名单。
- **不得放入 token**。未知字段会被拒绝。也不支持 URL 参数传入 token。

导出到一个不存在的目录：

```bash
.venv/bin/python -m project_tools frontend \
  --config frontend-site.json \
  --output /tmp/clusterlens-static
```

可加 `--ui examples/ui.json` 使用应用现有的严格 UI 配置。导出会渲染品牌占位符、生成 favicon / 可选 PNG、公开的 `clusterlens-config.json` 以及 `_headers`。不会覆盖已存在的目录或沿符号链接发布。

## 2. 配置中心的跨域白名单

在每个中心的私有 `server.json` 中增加前端站点的 **来源**，不是后端自己的地址：

```json
"cors_origins": ["https://dashboard.example.com"]
```

重启中心使其生效。此项默认缺省 / `[]`，即不启用跨域。若通过应用配置生成器管理，可用：

```bash
.venv/bin/python -m project_tools configure \
  --nodes examples/nodes.json \
  --url https://api-a.example.com/api/node/report \
  --output config/local \
  --cors-origins https://dashboard.example.com
```

省略 `--cors-origins` 保留已有值；单独传 `--cors-origins`（零个来源）显式重置为 `[]`。已有 viewer 和节点令牌仍保留。

CORS 只作用于 `/api/overview`、`/api/history`、`/api/export.csv`、`/api/runtime` 的读取和预检；不为节点上报、静态文件、未知路径或编码别名开放跨域。它允许 `Authorization`，不启用 Cookie / `Access-Control-Allow-Credentials`。有效 token 仍然必需，401 / 500 等错误也可由允许的前端读取。**CORS 不是鉴权或防火墙**，非浏览器客户端仍按原有鉴权规则访问。

旧中心没有跨域支持，必须先更新中心或使用同源反向代理。远程连接验证会检查受保护的 `/api/runtime` 应用标识及 overview 的基本形状；这不是针对任意未来版本的兼容性承诺。

## 3. 静态托管与安全头

把导出目录作为站点根目录，通过 HTTP(S) 托管，不能直接双击 `file://` 打开。当前资源地址为根路径，不支持前端子路径挂载。

- 前端和后端都推荐 HTTPS。HTTPS 前端会拒绝 HTTP 后端，不能用关闭浏览器安全检查来绕过。
- 浏览器所在机器必须能访问中心；公网静态站点不会替浏览器打通内网。内网 / 本地网络访问还可能需要浏览器权限。
- 对 `clusterlens-config.json` 使用 `Cache-Control: no-store`，不要把不存在的 JSON 请求重写成 `index.html`。
- 导出的 `_headers` 给支持此格式的静态托管平台使用；**Nginx 等不会自动读取它**，需要在服务器中配置对应响应头。
- 导出 HTML 同时包含 CSP / no-referrer meta，保护连接范围和引用来源；`frame-ancestors`、`X-Frame-Options`、`nosniff` 等仍需要 HTTP 响应头。

固定后端的安全头示例（TLS 证书和站点监听需自行预先配置）：

```nginx
add_header Cache-Control "no-store" always;
add_header X-Content-Type-Options "nosniff" always;
add_header Referrer-Policy "no-referrer" always;
add_header X-Frame-Options "DENY" always;
add_header Content-Security-Policy "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; connect-src 'self' https://api-a.example.com; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'" always;
```

前端每次加载时读取公开配置，不需要为地址变化重新运行 npm 构建。**如果改变允许的 origin，必须同步更新 HTML meta / HTTP CSP**；可以用同一份已构建资源重新导出到新目录，再切换静态站点目录。不要只编辑 JSON 后关闭 CSP。

旧的一体中心缺少配置端点（404）时，为兼容保留同源模式；配置读取的其他 HTTP 错误、无效 JSON、未知字段、超大响应或混合内容配置均停止启动，不自动换一个后端发送凭据。独立站点应始终发布导出工具生成的配置文件。

## 连接与凭据的生命周期

- 每个后端 origin 的 token、认证修订号、旧会话迁移和收藏分别保存。原有同源存储键不变；主题配色仍全站共用。
- 修改后端地址或选择其他连接时，清空尚未提交的 token。不会把当前中心的 token 自动发送给新地址。请求不携带 Cookie，也不跟随 HTTP 重定向。
- 新 token 先在隔离的内存状态中验证。失败不会覆盖或删除已有登录；验证期间另一标签页改变该中心的认证状态，也不会被旧验证结果覆盖。
- 切换成功后取消旧 API 请求并重新加载页面，丢弃旧中心的节点、详情、历史、筛选和分页状态；收藏按新中心重新读取。旧响应不能覆盖新页面或清除新中心的 token。页面导航锚点可保留。
- 当前标签页的选择优先保存在 sessionStorage，新标签页可使用最近一次选择。若无法保存连接选择，或验证后的新 token 无法在重载后读取，切换会明确失败，不静默使用其他地址 / 旧 token。允许可用的 sessionStorage 会话级回退。
- “退出登录”只退出当前中心；其他已保存中心仍可用。共享设备应逐一退出，或清除该前端站点的浏览器存储。
- 前端站点本身必须可信：它的脚本能读取用户输入和保存的所有中心 token。UI 的固定地址开关不是后端授权边界，不能防止掌控前端托管的攻击者窃取凭据。

## 验证

```bash
npm --prefix frontend test
npm --prefix frontend run test:connections
```

连接浏览器测试使用两个临时 SQLite 中心、两个本地静态站点和独立 Chrome profile；验证真实跨域预检 / 鉴权、固定模式、切换 / 重载、隔离收藏、错误凭据、延迟旧响应、CSV、移动端和退出。不会访问生产、SSH、真实 systemd 或 GPU。
