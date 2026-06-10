# Security Guidelines — 文献解析综述库

## 1. 前端 Token 存储策略

### 当前实现

- 所有认证 Token **仅存储在内存中**（React `useState`），不持久化到 `localStorage` 或 `sessionStorage`。
- 页面刷新后 Token 丢失，需要重新获取，这是**有意为之**的安全设计。
- 理由：`localStorage` 对同源下的任何 JS 代码可见，一旦存在 XSS 漏洞，攻击者可直接读取并外传 Token。

### 推荐的生产环境方案

在生产部署时，建议采用 **HttpOnly Cookie + CSRF Token** 方案：

```
┌──────────┐  登录请求   ┌──────────┐
│  前端     │ ──────────▶ │  后端     │
│          │ ◀────────── │          │
│          │  Set-Cookie: │          │
│          │  token=xxx;  │          │
│          │  HttpOnly;   │          │
│          │  Secure;     │          │
│          │  SameSite=   │          │
│          │  Strict      │          │
└──────────┘              └──────────┘
```

- **HttpOnly**：Cookie 不可被 JavaScript 读取，彻底防止 XSS 窃取 Token。
- **Secure**：仅通过 HTTPS 传输。
- **SameSite=Strict**：防止 CSRF 攻击。
- 配合 CSRF Token（放在请求头 `X-CSRF-Token` 中）实现双重防护。

## 2. CORS 配置建议

```python
# 后端 FastAPI 示例
from fastapi.middleware.cors import CORSMiddleware

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "https://your-domain.com",       # 生产环境域名
        "http://localhost:5173",          # 开发环境
    ],
    allow_credentials=True,              # 允许携带 Cookie
    allow_methods=["GET", "POST", "PUT", "DELETE"],
    allow_headers=["Authorization", "Content-Type", "X-CSRF-Token"],
)
```

**关键原则：**

- **禁止** `allow_origins=["*"]` 配合 `allow_credentials=True`——浏览器会拒绝此类响应。
- 仅列出受信任的域名。
- 生产环境必须使用 HTTPS。

## 3. API 认证最佳实践

### 3.1 Token 生命周期

| 环节 | 建议 |
|------|------|
| Access Token 有效期 | 15–30 分钟 |
| Refresh Token 有效期 | 7 天，存于 HttpOnly Cookie |
| Token 轮换 | Refresh 时同时轮换 Refresh Token（Refresh Token Rotation） |
| 吊销机制 | 服务端维护 Token 黑名单或版本号 |

### 3.2 请求头规范

```
Authorization: Bearer <access_token>
X-CSRF-Token: <csrf_token>          # 使用 Cookie 方案时必须
Content-Type: application/json
```

### 3.3 服务端校验清单

- [ ] 验证 Token 签名和有效期
- [ ] 验证 CSRF Token（当使用 Cookie 认证时）
- [ ] 对敏感操作实施速率限制
- [ ] 记录认证失败日志用于异常检测
- [ ] 使用常量时间比较防止时序攻击

## 4. XSS 防护措施

- 使用框架内置的自动转义（React 默认对 JSX 表达式进行 HTML 转义）。
- **禁止** `dangerouslySetInnerHTML`，除非内容经过 DOMPurify 等库消毒。
- 设置 Content-Security-Policy 响应头：

```
Content-Security-Policy: default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'
```

- 定期使用 `npm audit` 检查依赖漏洞。

## 5. 安全审计记录

| 日期 | 内容 | 状态 |
|------|------|------|
| 2026-06-10 | S2: 前端 Token 存储安全加固 — 确认无 localStorage/sessionStorage 持久化，添加安全注释 | ✅ 完成 |
