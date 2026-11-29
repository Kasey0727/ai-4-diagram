# XTeam 交付

输出目录位于会话 NFS 持久盘。先执行 `build_code_preview.py --review-png`，完成代码语义和 PNG 复核，并执行 finalize_review.py。交付清单：原生图、SVG、HTML、PNG、flow.json、analysis.md、provenance.json 及 evidence/；notes.json 是页面说明数据。

```bash
python3 scripts/serve_code_preview.py --directory <任务输出绝对目录> --drawio diagram.drawio --port 7777 --bind 0.0.0.0
curl -f --max-time 5 http://127.0.0.1:7777/diagram.html
curl -f --max-time 5 http://127.0.0.1:7777/api/diagram
```

端口从 5555/6666/7777/8888 选空闲的一个，不停止他人的进程。用环境支持的后台运行方式保留服务，健康检查重试应有界，不主动固定 sleep 数秒。不能用静态 http.server 代替写回服务。服务非持久，失效时从同一 NFS 输出目录重启。

平台实测示例使用以下预览卡格式；若安装环境解析格式不同，按其实际协议调整，不声称已上报成功：

````text
```wakeapp-app-preview
{"port":7777,"route":"/diagram.html","title":"代码实现流程"}
```
````

HTML 标题和说明包含版本核实边界；页脚的代码依据状态来自 provenance 与当前 XML hash。画布手工保存后提示待重新核实。用户点击“下载”会看到实际会话文件夹与 SVG/源文件名称，不在沙箱触发 Blob 下载。

最终回复简洁说明分析范围、仓库版本、未确认项和验证完成情况，同时列出实际文件夹、SVG、`.drawio` 与 analysis.md；告知预览失效后仍可从会话文件获取。先确认文件确实已出现在 artifacts 中。

## 已知环境与待确认

- 已有 XTeam 反馈 NFS 持久、进程非持久、CDN 可访问。无 CLI 时渲染优先探测 headless shell；`DRAWIO_CHROMIUM` 可覆盖，不默认加入忽略证书错误的参数。
- `embed.diagrams.net` 编辑器需要用户浏览器可访问。此前该环境无头 UA 出现过 403，不能因此添加无依据的 iframe 时序补丁或把自动化失败当作所有用户都无法使用。
- artifacts 是实时路径还是快照、写回后是否重新登记，仍需平台确认；不能只因 NFS 写入成功就保证已登记附件刷新。
- PNG 图片理解、代码引用稳定链接、检索配额与会话上下文复用仍待平台确认。没有视觉能力如实填 unavailable。
- ZIP 显式记录目录 0755；不包含 styles/ 或运行缓存。发布使用仓库根目录 `package_code2drawio.py`，每次迭代递增版本并保留旧 ZIP。
