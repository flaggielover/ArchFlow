# R16c · 本地原件归档

依赖 #24 的受控迁移。加载 migrations 中的 0002，非空时使用备份恢复。以项目为边界，服务端生成文件名。POST /api/projects/{pid}/assets 使用原始二进制，显式 x-local-use=allowed，文件名、来源和本地许可凭证引用依次用百分号编码的 x-filename、x-source、x-rights-ref，期限可用 x-expires-at。仅记录用户声明，凭证原件留本地，不核发许可。GET /{aid} 原字节，POST /{aid}/revoke 停止后续读取。外发始终禁止。

初始实现限静态 PNG、JPEG、WebP，默认 16 MiB 和 2400 万像素，可由服务构造参数下调。异常回滚。断电时可能留下未登记文件，恢复时必须对账，禁止自动认领。

在仓库外的集成副本按依赖叠加各包目录，使用 CI 锁定环境，从根目录运行 python -B -m pytest -p no:cacheprovider packages/A/R16c。Windows 自测使用自制样本。独立复验与合并另计。
