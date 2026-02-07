# DNS 域名测试工具 - 多 DNS 服务器对比

检测域名是否缺少 A/AAAA 记录，是否返回 Fake-IP (198.18.x.x)，并对比多个 DNS 服务器的解析结果。

## 功能

- 检测无 A 记录和无 AAAA 记录的域名
- 检测返回 Fake-IP (198.18.x.x) 的域名
- 多 DNS 服务器对比测试（阿里DNS、114DNS、Google、Cloudflare、OpenDNS）
- 使用 dig 或 nslookup 命令进行 DNS 查询
- 支持批量测试域名列表
- 生成详细的分类报告
- 支持并发查询（默认 10 线程）

## 环境要求

- Python 3.6+
- Linux/macOS/Windows（需要安装 dig 或 nslookup 命令）
- 推荐安装 dig 命令以获得更好的兼容性

## 安装

```bash
# 克隆或下载脚本
git clone <repo-url>
cd <repo-dir>

# 或直接下载脚本
curl -O https://raw.githubusercontent.com/username/dns_test.py
chmod +x dns_test.py
```

## 使用方法

### 测试域名列表

```bash
python3 dns_test.py domain-list.txt
```

### 指定输出文件

```bash
python3 dns_test.py domain-list.txt -o report.txt
```

### 测试单个域名

```bash
python3 dns_test.py -s dbankcloud.cn
```

### 调整并发线程数

```bash
python3 dns_test.py domain-list.txt -t 10
```

## 参数说明

| 参数              | 说明                                     |
|:------------------|:-----------------------------------------|
| `input`           | 域名列表文件（可选，与 `-s` 二选一）      |
| `-o, --output`    | 输出报告文件名（默认: dns_test_report.txt） |
| `-s, --single`    | 测试单个域名                             |
| `-t, --threads`   | 并发查询线程数（默认: 10）               |

## 域名列表格式

支持以下格式：

```text
# 完整域名
example.com

# 移除通配符前缀
*.example.com  →  example.com
+.example.com  →  example.com

# 忽略注释行
# 这是一行注释
```

示例文件 `domain-list.txt`：

```text
# 国内云服务商
+.dbankcloud.cn
+.huaweicloud.com
+.aliyun.com

# 运营商
+.10086.cn
+.10010.com
```

## 输出示例

```
============================================================
DNS 测试报告 - 多服务器对比
============================================================
测试时间: 2026-02-07 14:30:00
测试域名: 115
DNS服务器:
  - 阿里DNS (223.5.5.5)
  - 114DNS (114.114.114.114)
  - Google (8.8.8.8)
  - Cloudflare (1.1.1.1)
  - OpenDNS (208.67.222.222)

------------------------------------------------------------
【1】所有 DNS 均无记录 (无 A + 无 AAAA)
------------------------------------------------------------
  dbankcloud.cn
  hicloud.com
  ...

  共 48 个

------------------------------------------------------------
【2】无 A 记录，但有 AAAA 记录
------------------------------------------------------------
  ipv6-only.example.com

  共 1 个

------------------------------------------------------------
【3】所有 DNS 均返回 Fake-IP (198.18.x.x)
------------------------------------------------------------
  resolver1.opendns.com -> 198.18.12.64
  detectportal.firefox.com -> 198.18.12.61

  共 9 个

------------------------------------------------------------
【4】部分 DNS 返回 Fake-IP
------------------------------------------------------------
  example.com
    阿里DNS: 198.18.12.65
    114DNS: 1.2.3.4
    Google: 198.18.12.65

  共 2 个

------------------------------------------------------------
【5】有 A 记录，无 AAAA 记录
------------------------------------------------------------
  example.org
  example.net

  共 58 个

------------------------------------------------------------
【6】有 A 记录，也有 AAAA 记录
------------------------------------------------------------
  google.com
  facebook.com

  共 9 个

============================================================
摘要
============================================================
  无 A + 无 AAAA:   48
  无 A + 有 AAAA:   1
  全部 Fake-IP:     9
  部分 Fake-IP:     2
  有 A 无 AAAA:     58
  有 A 有 AAAA:     9
  结果不一致:       0
============================================================
```

## 常见问题

### 1. 所有域名都显示无 DNS 记录？

检查网络连接和 DNS 设置：

```bash
# 测试 DNS 是否正常
nslookup dbankcloud.cn

# 查看当前 DNS 服务器
cat /etc/resolv.conf
```

### 2. 如何更换 DNS 服务器？

修改脚本中的 `DNS_SERVERS` 列表（位于第21-27行），添加或删除DNS服务器：

```python
DNS_SERVERS = [
    ('223.5.5.5', '阿里DNS'),
    ('114.114.114.114', '114DNS'),
    ('8.8.8.8', 'Google'),
    ('1.1.1.1', 'Cloudflare'),
    ('208.67.222.222', 'OpenDNS'),
    # 添加新的DNS服务器
    ('9.9.9.9', 'Quad9'),
]

### 3. 脚本需要 dig 还是 nslookup？

脚本会优先使用 `dig` 命令（Linux/macOS），如果不可用则回退到 `nslookup`（Windows）。

**Linux/macOS 安装 dig：**
```bash
# Ubuntu/Debian
sudo apt-get install dnsutils

# CentOS/RHEL
sudo yum install bind-utils

# macOS（通常已预装）
brew install bind
```

**Windows 注意事项：**
- Windows 通常预装 `nslookup`，无需额外安装
- 如需更好的兼容性，可以安装 Windows 版的 dig（如 BIND 工具集）

### 4. 如何测试更多域名？

```bash
# 性能测试
time python3 dns_test.py domain-list.txt
```

## 原理说明

- 使用 `dig` 或 `nslookup` 命令查询 DNS 记录
- 支持 5 个公共 DNS 服务器对比测试：阿里DNS、114DNS、Google、Cloudflare、OpenDNS
- Fake-IP 范围：198.18.0.0/15 (RFC 6897 保留地址)
- 自动检测系统可用的 DNS 查询工具（优先使用 dig）
- 支持并发查询以提高测试效率

## 许可证

MIT License
