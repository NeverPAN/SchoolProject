# 21. 前端工作台改版与本地验收

## 项目进展

前端负责照片、任务和模型交互，FastAPI 管理项目及产物，Redis/RQ Worker 负责执行。已有成果包括全量重建、版本更新、区域提取、通用局部融合和按发布门槛生成的网格补丁。真实运行证据及几何质量边界见 [项目总览](../项目总览.md) 和 [集成系统迭代](20-integrated-system.md)。本轮在 Windows 本机用独立的 SQLite 数据库、本地 Redis 和 Mock Worker 验证浏览器流程。

## 检查与修正

| 操作 | 原有问题 | 本轮行为 |
| --- | --- | --- |
| 项目与照片 | 加载失败主要靠短暂提示，缩略图失败看起来仍在加载，上传后照片质量需另点检查 | 项目区分空列表与加载错误。上传后自动质检，按照片展示警告原因，失败文件和缩略图可分别重试。 |
| 创建任务 | 界面缺少现有的 `speed` 预设，可选出「关稠密、开网格」的组合，提交后需要再找任务 | 增加提速预设，按参数依赖控制网格选项。准备区根据照片和任务状态给出下一步，提交成功后直达任务。 |
| 任务进度 | 恢复终态任务后可能继续停留在旧状态。局部更新和网格补丁的日志过滤缺少实际阶段。 | 恢复后恢复轮询，短时请求失败后自动重试。日志按实际阶段提供筛选。任务成功后关联本次发布的模型。 |
| 模型成果 | 部分几何数量和结果语义难辨。已有顶部视角诊断只在任务证据中可见。 | 按点云和网格显示适用的数量。查看器读取既有清单，在相关模型上显示顶部视角不足或补丁插值提示。 |
| 界面 | 项目列表、运行状态和高级配置的视觉权重接近，移动端较难定位主要动作 | 登录页、项目卡片、项目下一步、任务进度与 3D 查看器使用统一风格。主要操作按当前状态显示，查看器提供操作提示和明确的项目返回入口。 |

## 本地启动

使用已安装 Python、Node.js 和 Redis 的开发机。Windows 可在 WSL 中运行 Redis。使用独立的本地 Redis 实例，以下示例使用端口 `16383`。

```sh
python -m pip install -r backend/requirements.txt
npm --prefix frontend ci
npm --prefix frontend run build
```

在一个终端运行本地 Redis，然后在另一个终端从仓库根目录启动工作台。

```sh
redis-server --bind 127.0.0.1 --port 16383
```

```sh
python scripts/run_local_mock.py
```

启动器检查构建产物和端口，启动 API 与 Mock Worker，在数据库可用且 Worker 加入队列后输出预览地址 [http://127.0.0.1:18086](http://127.0.0.1:18086)。默认数据和日志在 `data/local-mock/`，可用 `--port`、`--redis-port`、`--data-dir` 指定独立环境。按 Ctrl+C 退出前台启动器。

## 验证

| 命令 | 结果 |
| --- | --- |
| `npm --prefix frontend test` | 9 项通过，覆盖局部照片筛选、区域操作、点云字段和贴图能力。 |
| `npm --prefix frontend run build` | 通过，产出 Vite 生产构建。 |
| `python scripts/browser_mock_e2e.py --base-url http://127.0.0.1:18086` | 实际本地 API、数据库、Redis、RQ Worker 和 Chromium 走通注册、项目创建、部分上传失败、自动质检、缩略图重试、任务读取错误恢复、取消与恢复、WebGL 与 GLB 下载哈希校验。390 px 项目页通过页面宽度检查。 |
| `python scripts/phase8_gui_test.py` | Chromium 夹具通过区域提取、提交重试、父模型选区、归档与普通模型导航。新增顶部视角诊断的显示检查。 |
| 在 `backend/` 运行 `python -X utf8 -m pytest -q --disable-warnings` | 前端改版时为 180 项通过、2 项失败。后续已修复，见下方 Windows 复测。 |

浏览器测试依赖可用 `python -m pip install playwright` 和 `python -m playwright install chromium` 安装。测试截图由本地浏览器生成。Mock 文件使用合成几何，用于检查交互和数据传递。真实 COLMAP 的建模质量、GPU 耗时和集群部署仍按各自协议验收。

![桌面端项目页与自动质检](assets/local-frontend-photos.png)

![本地三维模型查看器](assets/local-frontend-viewer.png)

[查看移动端项目页](assets/local-frontend-mobile.png)

## Windows 临时目录清理复测

在 Windows 上复现了父文件变更和模拟 GPU 阶段取消两种失败。异常保留局部数组时，原先依赖数组回收的文件映射仍占用点云文件，临时目录因而无法移除。种子局部重建、通用局部融合和网格补丁统一使用有明确作用域的只读 PLY 映射。作用域结束时先关闭映射和文件句柄，再清理临时目录。发布前也先关闭暂存点云的映射，再原子重命名。原有阶段日志、取消和输入完整性校验继续生效。

| 命令 | Windows 复测结果 |
| --- | --- |
| 在 `backend/` 运行 `python -X utf8 -m pytest -q --disable-warnings tests/test_local_reconstruction.py tests/test_local_general.py tests/test_local_mesh_patch.py` | 38 项通过，包含原先失败的两项。成功、取消及拒绝发布时的临时目录均按对应断言清理。 |
| 在 `backend/` 运行 `python -X utf8 -m pytest -q --disable-warnings` | 182 项通过。 |
| 在 `frontend/` 运行 `npm run build` | 前端生产构建通过。 |

本地体验站点用独立的 SQLite 数据库与 Redis 队列，入口为 [http://127.0.0.1:18087](http://127.0.0.1:18087)。示例项目使用四张合成照片，并预先跑完了模拟重建。
