#!/usr/bin/env python3
"""
DNS 域名测试工具 - 多 DNS 服务器对比
- 检测无 A/AAAA 记录的域名
- 检测 Fake-IP (198.18.x.x)
- 多 DNS 服务器对比测试
"""
import sys
import socket
import ipaddress
import argparse
import subprocess
import re
from concurrent.futures import ThreadPoolExecutor, as_completed
import time
from datetime import datetime

FAKE_IP_NET = ipaddress.ip_network('198.18.0.0/15')

# DNS 服务器列表
DNS_SERVERS = [
    ('223.5.5.5', '阿里DNS'),
    ('114.114.114.114', '114DNS'),
    ('8.8.8.8', 'Google'),
    ('1.1.1.1', 'Cloudflare'),
    ('208.67.222.222', 'OpenDNS'),
]

def is_fake_ip(ip_str):
    """检测 IP 是否在 Fake-IP 范围 (198.18.x.x)"""
    try:
        ip = ipaddress.ip_address(ip_str)
        return ip in FAKE_IP_NET
    except ValueError:
        return False

def query_dns_with_dig(domain, dns_ip):
    """使用 dig 命令查询 A 和 AAAA 记录"""
    a_records = []
    aaaa_records = []
    try:
        # 查询 A 记录
        result = subprocess.run(
            ['dig', '@' + dns_ip, domain, '+short', '+time=2', '+tries=1', 'A'],
            capture_output=True, text=True, timeout=5
        )
        output = result.stdout.strip()
        if output:
            for line in output.split('\n'):
                line = line.strip()
                if re.match(r'^(\d+\.){3}\d+$', line):
                    a_records.append(line)

        # 查询 AAAA 记录
        result = subprocess.run(
            ['dig', '@' + dns_ip, domain, '+short', '+time=2', '+tries=1', 'AAAA'],
            capture_output=True, text=True, timeout=5
        )
        output = result.stdout.strip()
        if output:
            for line in output.split('\n'):
                line = line.strip()
                if re.match(r'^[0-9a-fA-F:]+$', line):
                    aaaa_records.append(line)
    except (FileNotFoundError, subprocess.TimeoutExpired, Exception):
        pass
    return a_records, aaaa_records

def query_dns_with_nslookup(domain, dns_ip):
    """使用 nslookup 命令查询 A 和 AAAA 记录（备用）"""
    a_records = []
    aaaa_records = []
    try:
        result = subprocess.run(
            ['nslookup', domain, dns_ip],
            capture_output=True, text=True, timeout=5
        )
        output = result.stdout.strip()
        for line in output.split('\n'):
            line = line.strip()
            # 匹配 IPv4 地址
            if re.match(r'^(Address|Addresses):\s*(\d+\.\d+\.\d+\.\d+)', line):
                match = re.search(r'(\d+\.\d+\.\d+\.\d+)', line)
                if match:
                    ip = match.group(1)
                    if not is_fake_ip(ip):
                        a_records.append(ip)
            # 匹配 IPv6 地址
            if re.match(r'^(Address|Addresses):\s*([0-9a-fA-F:]+)', line):
                match = re.search(r'([0-9a-fA-F:]+)', line)
                if match:
                    aaaa_records.append(match.group(1))
    except (FileNotFoundError, subprocess.TimeoutExpired, Exception):
        pass
    return list(set(a_records)), list(set(aaaa_records))

def query_domain_all_dns(domain):
    """使用所有 DNS 服务器查询域名"""
    results = {}

    # 优先使用 dig（Linux/macOS）
    use_dig = True
    try:
        subprocess.run(['dig', '-v'], capture_output=True, check=True)
    except (FileNotFoundError, subprocess.CalledProcessError):
        use_dig = False

    for dns_ip, dns_name in DNS_SERVERS:
        try:
            if use_dig:
                a_records, aaaa_records = query_dns_with_dig(domain, dns_ip)
            else:
                a_records, aaaa_records = query_dns_with_nslookup(domain, dns_ip)

            fake_ips = [ip for ip in a_records if is_fake_ip(ip)]
            results[dns_name] = {
                'ip': dns_ip,
                'a_records': a_records,
                'aaaa_records': aaaa_records,
                'has_fake': len(fake_ips) > 0,
                'fake_ips': fake_ips,
                'has_real': any(not is_fake_ip(ip) for ip in a_records)
            }
        except Exception:
            results[dns_name] = {
                'ip': dns_ip,
                'a_records': [],
                'aaaa_records': [],
                'has_fake': False,
                'fake_ips': [],
                'has_real': False
            }
    return results

def parse_domain_list(filename):
    """从文件解析域名列表"""
    domains = []
    with open(filename, 'r', encoding='utf-8') as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith('#'):
                continue
            # 移除通配符前缀
            if line.startswith('*.'):
                domain = line[2:].strip()
            elif line.startswith('+.'):
                domain = line[2:].strip()
            else:
                domain = line.strip()
            # 跳过仍包含通配符的
            if '*' in domain:
                continue
            if domain:
                domains.append(domain)
    return domains

def generate_report(results, output_file=None):
    """生成测试报告"""
    all_no_dns = []      # 所有 DNS 都无记录（无 A 且无 AAAA）
    no_a_has_aaaa = []   # 无 A 记录，但有 AAAA 记录
    all_fake_ip = []     # 所有 DNS 都返回 Fake-IP
    inconsistent = []    # DNS 结果不一致
    normal = []         # 所有 DNS 都返回正常 IP
    partial_fake = []    # 部分 DNS 返回 Fake-IP
    has_a_no_aaaa = []  # 有 A 记录，但无 AAAA 记录
    has_a_has_aaaa = []  # 有 A 记录，也有 AAAA 记录

    for domain, dns_results in results.items():
        # 汇总各 DNS 的结果
        total_has_a = 0
        total_has_aaaa = 0
        total_has_fake = 0
        total_has_real = 0

        for name, data in dns_results.items():
            if len(data['a_records']) > 0:
                total_has_a += 1
            if len(data['aaaa_records']) > 0:
                total_has_aaaa += 1
            if data['has_fake']:
                total_has_fake += 1
            if data['has_real']:
                total_has_real += 1

        # 分类
        if total_has_a == 0 and total_has_aaaa == 0:
            all_no_dns.append((domain, dns_results))
        elif total_has_a == 0 and total_has_aaaa > 0:
            no_a_has_aaaa.append((domain, dns_results))
        elif total_has_fake == len(DNS_SERVERS):
            all_fake_ip.append((domain, dns_results))
        elif total_has_fake > 0 and total_has_real > 0:
            partial_fake.append((domain, dns_results))
        elif total_has_real == len(DNS_SERVERS):
            # 进一步细分有 A 记录的情况
            if total_has_aaaa > 0:
                has_a_has_aaaa.append((domain, dns_results))
            else:
                has_a_no_aaaa.append((domain, dns_results))
            normal.append((domain, dns_results))
        else:
            inconsistent.append((domain, dns_results))

    # 生成报告
    lines = []
    lines.append("=" * 60)
    lines.append("DNS 测试报告 - 多服务器对比")
    lines.append("=" * 60)
    lines.append(f"测试时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    lines.append(f"测试域名: {len(results)}")
    lines.append(f"DNS服务器:")
    for ip, name in DNS_SERVERS:
        lines.append(f"  - {name} ({ip})")
    lines.append("")

    # 1. 所有 DNS 都无记录（无 A 且无 AAAA）
    lines.append("-" * 60)
    lines.append("【1】所有 DNS 均无记录 (无 A + 无 AAAA)")
    lines.append("-" * 60)
    if all_no_dns:
        for domain, _ in all_no_dns:
            lines.append(f"  {domain}")
        lines.append(f"\n  共 {len(all_no_dns)} 个")
    else:
        lines.append("  无")
    lines.append("")

    # 2. 无 A 记录，但有 AAAA 记录
    lines.append("-" * 60)
    lines.append("【2】无 A 记录，但有 AAAA 记录")
    lines.append("-" * 60)
    if no_a_has_aaaa:
        for domain, dns_results in no_a_has_aaaa:
            lines.append(f"\n  {domain}")
            # 显示各 DNS 的 AAAA 结果
            for name, data in dns_results.items():
                if data['aaaa_records']:
                    lines.append(f"    {name}: AAAA={len(data['aaaa_records'])}")
                else:
                    lines.append(f"    {name}: 无 AAAA")
        lines.append(f"\n  共 {len(no_a_has_aaaa)} 个")
    else:
        lines.append("  无")
    lines.append("")

    # 3. 所有 DNS 都返回 Fake-IP
    lines.append("-" * 60)
    lines.append("【3】所有 DNS 均返回 Fake-IP (198.18.x.x)")
    lines.append("-" * 60)
    if all_fake_ip:
        for domain, dns_results in all_fake_ip:
            fake_ips = list(set(dns_results['阿里DNS']['fake_ips'])) if '阿里DNS' in dns_results else []
            lines.append(f"  {domain} -> {', '.join(fake_ips)}")
        lines.append(f"\n  共 {len(all_fake_ip)} 个")
    else:
        lines.append("  无")
    lines.append("")

    # 4. 部分 DNS 返回 Fake-IP
    if partial_fake:
        lines.append("-" * 60)
        lines.append("【4】部分 DNS 返回 Fake-IP")
        lines.append("-" * 60)
        for domain, dns_results in partial_fake:
            lines.append(f"\n  {domain}")
            for name, data in dns_results.items():
                if data['has_fake']:
                    lines.append(f"    {name}: {', '.join(data['fake_ips'])}")
                elif data['a_records']:
                    lines.append(f"    {name}: {', '.join(data['a_records'])}")
        lines.append(f"\n  共 {len(partial_fake)} 个")
        lines.append("")

    # 5. 有 A 记录，无 AAAA 记录
    if has_a_no_aaaa:
        lines.append("-" * 60)
        lines.append("【5】有 A 记录，无 AAAA 记录")
        lines.append("-" * 60)
        for domain, _ in has_a_no_aaaa:
            lines.append(f"  {domain}")
        lines.append(f"\n  共 {len(has_a_no_aaaa)} 个")
        lines.append("")

    # 6. 有 A 记录，也有 AAAA 记录
    if has_a_has_aaaa:
        lines.append("-" * 60)
        lines.append("【6】有 A 记录，也有 AAAA 记录")
        lines.append("-" * 60)
        for domain, _ in has_a_has_aaaa:
            lines.append(f"  {domain}")
        lines.append(f"\n  共 {len(has_a_has_aaaa)} 个")
        lines.append("")

    # 7. DNS 结果不一致
    if inconsistent:
        lines.append("-" * 60)
        lines.append("【7】DNS 结果不一致")
        lines.append("-" * 60)
        for domain, dns_results in inconsistent:
            lines.append(f"\n  {domain}")
            for name, data in dns_results.items():
                if data['a_records']:
                    lines.append(f"    {name}: {', '.join(data['a_records'])}")
                else:
                    lines.append(f"    {name}: 无记录")
        lines.append(f"\n  共 {len(inconsistent)} 个")
        lines.append("")

    # 摘要
    lines.append("=" * 60)
    lines.append("摘要")
    lines.append("=" * 60)
    lines.append(f"  无 A + 无 AAAA:   {len(all_no_dns)}")
    lines.append(f"  无 A + 有 AAAA:   {len(no_a_has_aaaa)}")
    lines.append(f"  全部 Fake-IP:    {len(all_fake_ip)}")
    lines.append(f"  部分 Fake-IP:    {len(partial_fake)}")
    lines.append(f"  有 A 无 AAAA:    {len(has_a_no_aaaa)}")
    lines.append(f"  有 A 有 AAAA:    {len(has_a_has_aaaa)}")
    lines.append(f"  结果不一致:      {len(inconsistent)}")
    lines.append("")
    lines.append("=" * 60)

    report_text = "\n".join(lines)

    # 打印到控制台
    print(report_text)

    # 保存到文件
    if output_file:
        with open(output_file, 'w', encoding='utf-8') as f:
            f.write(report_text)
        print(f"\n报告已保存到: {output_file}")

def main():
    parser = argparse.ArgumentParser(
        description='DNS 域名测试工具 - 多 DNS 服务器对比',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
示例:
  python3 dns_test.py domain-list.txt           # 测试域名列表
  python3 dns_test.py domain-list.txt -o r.txt  # 指定输出文件
  python3 dns_test.py -s dbankcloud.cn          # 测试单个域名
        """
    )
    parser.add_argument('input', nargs='?', help='域名列表文件')
    parser.add_argument('-s', '--single', metavar='DOMAIN', help='测试单个域名')
    parser.add_argument('-o', '--output', metavar='FILE', default='dns_test_report.txt',
                        help='输出报告文件名 (默认: dns_test_report.txt)')
    parser.add_argument('-t', '--threads', type=int, default=10, metavar='N',
                        help='并发查询线程数 (默认: 10)')

    args = parser.parse_args()

    results = {}

    if args.single:
        # 测试单个域名
        domain = args.single
        print(f"测试域名: {domain}")
        dns_results = query_domain_all_dns(domain)
        results[domain] = dns_results
        print("\n各 DNS 服务器结果:")
        for name, data in dns_results.items():
            if data['a_records']:
                fake = [ip for ip in data['a_records'] if is_fake_ip(ip)]
                real = [ip for ip in data['a_records'] if not is_fake_ip(ip)]
                if fake:
                    print(f"  {name}: Fake-IP -> {', '.join(fake)}")
                if real:
                    print(f"  {name}: 正常 -> {', '.join(real)}")
            else:
                print(f"  {name}: 无记录")
    else:
        # 测试域名列表
        if not args.input:
            parser.print_help()
            sys.exit(1)

        input_file = args.input
        print(f"解析域名列表: {input_file}")
        domains = parse_domain_list(input_file)
        print(f"共 {len(domains)} 个域名待测试")
        print(f"使用 {len(DNS_SERVERS)} 个 DNS 服务器")

        max_workers = args.threads
        start_time = time.time()

        with ThreadPoolExecutor(max_workers=max_workers) as executor:
            future_to_domain = {
                executor.submit(query_domain_all_dns, domain): domain
                for domain in domains
            }
            for future in as_completed(future_to_domain):
                domain = future_to_domain[future]
                try:
                    dns_results = future.result()
                    results[domain] = dns_results

                    # 统计结果
                    has_fake = any(d['has_fake'] for d in dns_results.values())
                    has_a = any(len(d['a_records']) > 0 for d in dns_results.values())
                    if has_fake:
                        status = "Fake-IP"
                    elif has_a:
                        status = "正常"
                    else:
                        status = "无记录"
                    print(f"  {domain}: {status}")
                except Exception as e:
                    print(f"  {domain}: ERROR {e}")
                    results[domain] = {}

        elapsed = time.time() - start_time
        print(f"\n测试完成，耗时 {elapsed:.2f} 秒")

    generate_report(results, args.output)

if __name__ == '__main__':
    main()