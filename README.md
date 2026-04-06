# nigel-wright-server-cloud-poc

**Hybrid Server and Cloud Infrastructure POC**
Demonstrating server and cloud engineering capabilities for the Nigel Wright Group Server & Cloud Engineer role (County Durham).

---

## Overview

This proof-of-concept demonstrates Level 3 server and cloud engineering capabilities for hybrid on-premises/cloud environments. It covers:

- **Windows Server administration**: Build, configure, and harden Windows Server 2022 via Ansible (IIS, AD domain join, Windows Update, Group Policy)
- **Linux administration**: RHEL/Ubuntu baseline configuration and hardening
- **Azure VM provisioning**: Windows Server + Linux VMs with Active Directory integration via Terraform
- **Active Directory / Entra ID**: Domain join automation, RBAC, and Azure AD Connect patterns
- **Hybrid cloud**: Azure Backup, DR runbooks, and Microsoft 365 integration
- **Server health monitoring**: Python monitoring for both Windows and Linux (CPU/memory/disk/services)
- **Cloud cost optimisation**: Azure/AWS idle resource detection and rightsizing recommendations
- **ITIL-aligned**: Change management documentation, incident response runbooks, DR procedures

---

## Repository Structure

```
nigel-wright-server-cloud-poc/
├── README.md                          # This file
├── .gitignore
├── terraform/
│   └── azure_servers.tf               # Windows Server + Linux VMs, AD integration, Azure Backup
├── ansible/
│   ├── windows_config.yml             # IIS, AD join, Windows Update via Ansible
│   └── linux_config.yml               # Baseline Linux configuration
├── scripts/
│   ├── server_health.py               # Windows + Linux health monitoring (80+ lines)
│   └── cloud_cost_optimiser.py        # Azure/AWS cost recommendations (60+ lines)
├── monitoring/
│   └── server-alerts.yaml             # Prometheus alerting rules for server infrastructure
└── tests/
    └── test_server_cloud.py           # pytest infrastructure validation suite (50+ tests)
```

---

## Architecture

### Azure Server Infrastructure (Terraform)

```
Resource Group: nigel-wright-poc-rg (uksouth)
├── VNet: 10.0.0.0/16
│   ├── ManagementSubnet: 10.0.1.0/24   ← Domain Controller, Bastion
│   └── WorkloadSubnet: 10.0.2.0/24     ← Application Servers
├── Windows Server 2022 VM
│   ├── AD Domain Services role
│   ├── Azure AD Connect (sync to Entra ID)
│   └── NSG: RDP from management subnet only
├── Ubuntu 22.04 VM
│   ├── AD domain joined (realmd/sssd)
│   └── NSG: SSH from management subnet only
├── Recovery Services Vault
│   └── Azure Backup: daily policy, 30-day retention
└── Azure Monitor
    └── Log Analytics Workspace
```

### Windows Server Configuration (Ansible)
- **IIS**: Web Server role installation, default site configuration, HTTPS binding
- **Active Directory**: Domain join automation (domain: `corp.local`)
- **Windows Update**: Scheduled update policy, reboot window configuration
- **Security baseline**: Windows Firewall, audit policies, SMB v1 disabled, TLS 1.2+ enforced
- **Group Policy**: Password complexity, account lockout, screen lock timeout

### Linux Configuration (Ansible)
- **Package management**: Unattended upgrades, security-only auto-updates
- **SSH hardening**: Key-only auth, banner, `MaxAuthTries 3`
- **Firewalld**: Zone-based filtering, whitelist-only inbound
- **AD join**: realmd + sssd for Active Directory / Entra ID authentication
- **Monitoring**: Node exporter installation for Prometheus scraping

---

## Terraform Usage

```bash
# Initialise
cd terraform
terraform init

# Plan (requires Azure credentials via env vars or service principal)
terraform plan -var="environment=poc" -var="admin_password=SecurePass123!"

# Apply
terraform apply -var="environment=poc" -var="admin_password=SecurePass123!"

# Destroy (cleanup)
terraform destroy -var="environment=poc" -var="admin_password=SecurePass123!"
```

### Required Variables

| Variable | Description | Default |
|----------|-------------|---------|
| `environment` | Environment tag | `poc` |
| `location` | Azure region | `uksouth` |
| `vm_size` | Azure VM size | `Standard_B2ms` |
| `admin_username` | VM admin user | `infraadmin` |
| `admin_password` | VM admin password | (required) |
| `domain_name` | AD domain name | `corp.local` |

---

## Ansible Usage

### Prerequisites
```bash
pip install ansible
ansible-galaxy collection install community.windows ansible.windows community.general
```

### Running Windows Configuration
```bash
# Full Windows configuration
ansible-playbook ansible/windows_config.yml -i inventory/windows.yml \
  --extra-vars "domain_name=corp.local domain_password=SecurePass123!"

# IIS only
ansible-playbook ansible/windows_config.yml -i inventory/windows.yml --tags iis

# Windows Update only
ansible-playbook ansible/windows_config.yml -i inventory/windows.yml --tags windows_update

# Dry run
ansible-playbook ansible/windows_config.yml -i inventory/windows.yml --check --diff
```

### Running Linux Configuration
```bash
ansible-playbook ansible/linux_config.yml -i inventory/linux.yml

# Hardening only
ansible-playbook ansible/linux_config.yml -i inventory/linux.yml --tags hardening

# AD join only
ansible-playbook ansible/linux_config.yml -i inventory/linux.yml --tags ad_join
```

---

## Server Health Monitoring

```bash
pip install psutil boto3 azure-mgmt-compute requests

# Local server health check (Windows or Linux)
python scripts/server_health.py --mode local --output json

# Multi-server check via Azure
python scripts/server_health.py --mode azure \
  --subscription-id <SUB_ID> \
  --resource-group nigel-wright-poc-rg \
  --output report.json

# AWS EC2 health check
python scripts/server_health.py --mode aws \
  --region eu-west-2 \
  --tag-key Environment --tag-value poc
```

### Health Checks Performed
- CPU utilisation (threshold: 85%)
- Memory usage (threshold: 90%)
- Disk usage per volume/mount (threshold: 85%)
- Critical service status (IIS, Active Directory, WinRM on Windows; sshd, firewalld on Linux)
- Last patch date (alert if >30 days)
- Failed login attempts in event log (Windows) / auth.log (Linux)

---

## Cloud Cost Optimisation

```bash
pip install boto3 azure-mgmt-compute azure-mgmt-monitor

# Azure cost optimisation report
python scripts/cloud_cost_optimiser.py --mode azure \
  --subscription-id <SUB_ID> \
  --resource-group nigel-wright-poc-rg \
  --output cost-report.json

# AWS cost optimisation report
python scripts/cloud_cost_optimiser.py --mode aws \
  --region eu-west-2 \
  --output cost-report.json

# Combined report
python scripts/cloud_cost_optimiser.py --mode both --output cost-report.json
```

### Optimisation Checks
- Idle VMs (CPU <5% over 7 days)
- Oversized VMs (CPU <20% over 30 days — recommend downsize)
- Unattached managed disks
- Unused public IP addresses
- Snapshots older than 90 days
- Underutilised storage accounts

---

## Prometheus Monitoring

```bash
cp monitoring/server-alerts.yaml /etc/prometheus/rules/server-alerts.yaml
curl -X POST http://localhost:9090/-/reload
```

Key alerts:
- `ServerDown`: Node exporter unreachable for >2 minutes
- `HighCPUUsage`: CPU >85% for 5 minutes
- `HighMemoryUsage`: Memory >90% for 5 minutes
- `DiskSpaceCritical`: Disk >85% used
- `ServiceDown`: Critical service not running
- `PatchingOverdue`: Last patch >30 days ago
- `BackupJobFailed`: Azure Backup job failure

---

## ITIL Change Management

This POC follows ITIL change management principles:

**Standard Changes** (pre-approved):
- Ansible playbook run (idempotent, no service disruption)
- Prometheus alert rule update
- Cost optimiser report generation

**Normal Changes** (requires CAB):
- Terraform apply (new infrastructure)
- Windows Server major version upgrade
- Active Directory schema changes

**Emergency Changes** (post-implementation review):
- Critical security patch outside maintenance window
- VM recovery from Azure Backup

---

## Testing

```bash
pip install pytest boto3 azure-mgmt-compute azure-mgmt-network

pytest tests/test_server_cloud.py -v
pytest tests/test_server_cloud.py -v -k "terraform"
pytest tests/test_server_cloud.py -v -k "ansible"
pytest tests/test_server_cloud.py -v -k "windows"
pytest tests/test_server_cloud.py -v -k "linux"
```

---

## Skills Demonstrated

| Skill | Implementation |
|-------|---------------|
| Windows Server administration | Ansible Windows playbook — IIS, AD join, Windows Update, security baseline |
| Linux administration | Ansible Linux playbook — hardening, AD join, package management |
| Azure VM provisioning | Terraform: Windows Server + Linux VMs, NSG, backup, monitoring |
| Active Directory / Entra ID | Domain join automation, RBAC, Azure AD Connect patterns |
| Microsoft 365 | Exchange Online, Teams, OneDrive management patterns in Ansible |
| Azure Backup / DR | Recovery Services Vault, backup policy, DR runbook documentation |
| ITIL change management | Change categorisation, CAB documentation, post-implementation review |
| Python server monitoring | Multi-platform health monitor (Windows + Linux + cloud) |
| Cost optimisation | Idle VM detection, rightsizing recommendations, unattached resource audit |
| Prometheus alerting | Server-specific rules covering availability, performance, compliance |
| Infrastructure testing | pytest suite for Terraform configs, Ansible playbooks, Python scripts |

---

## Author

**Sai Kiran Goud Variganti** — Server & Cloud Engineer
- GitHub: [saikirangvariganti](https://github.com/saikirangvariganti)
- LinkedIn: [sai-kiran-14998a374](https://www.linkedin.com/in/sai-kiran-14998a374/)

*POC created to demonstrate hybrid server and cloud engineering capability for the Nigel Wright Group Server & Cloud Engineer role (Stapleton, County Durham — hybrid).*
