# 法律咨询助手 —— 基于TF-IDF与朴素贝叶斯的法律咨询系统（前端）

技术栈：Vite 5 + Vue 3（`<script setup>`）+ Vue Router 4 + Pinia + Element Plus + Axios + ECharts 5 + markdown-it。

## 环境要求

- Node.js 18+（推荐 22）
- 业务后端 `legal-consult-server` 运行在 `http://localhost:8080`，问答算法服务 `qa-engine` 运行在 `http://localhost:8090`

## 安装与启动

```bash
npm install
npm run dev
```

访问 http://localhost:5180 （端口固定，被占用时直接报错，不会自动换端口）。开发环境下 `/api` 与 `/files` 请求由 Vite 代理到 `http://localhost:8080`（见 `vite.config.js`）。

初始管理员账号：`admin / admin123`；dev 环境另有 `user1 / 123456`（咨询用户）、`lawyer1 / 123456`（律师）。

## 构建

```bash
npm run build
```

产物输出到 `dist/`，可用 `npm run preview` 本地预览。部署时由 Nginx 等把 `/api` 反向代理到后端，并对前端路由做 history 回退：

```nginx
location / {
  try_files $uri $uri/ /index.html;
}
location /api/ {
  proxy_pass http://127.0.0.1:8080;
}
```

## 目录结构

```
src/
  api/          接口封装（request.js 为 axios 实例）
  components/   公共组件（QaResultPanel.vue：展示分词、分类概率、检索得分等算法中间结果）
  layouts/      顶部导航布局（用户/律师）、侧边栏布局（管理员）
  router/       路由与按角色的路由守卫
  stores/       Pinia 用户状态（持久化到 localStorage）
  styles/       全局样式
  utils/        工具函数（markdown 渲染、时间格式化、类别与答复状态常量）
  views/        页面（user / lawyer / admin / common）
```

## 角色与页面

| 角色 | 页面 |
|---|---|
| 公共 | 登录、注册（咨询用户 / 律师） |
| USER | 智能咨询（四段式答复、算法分析过程、低置信度时选择类别、转交律师）、法条查询（按法律/类别/关键词）、找律师（预约时可附带咨询记录）、我的（个人信息/修改密码/我的预约/我的收藏） |
| LAWYER | 资质认证、预约处理（查看用户转交的咨询记录）、个人信息 |
| ADMIN | 数据看板、用户管理、律师审核、法条管理、算法管理（问答调试/模型参数/评估报告/重建索引）、公告管理、咨询记录 |
