"""
test_server_cloud.py — Server & Cloud Infrastructure Validation Test Suite
nigel-wright-server-cloud-poc

Tests Terraform configs, Ansible playbooks, Python scripts, and monitoring
rules without requiring live infrastructure.

Run: pytest tests/test_server_cloud.py -v

Author: Sai Kiran Goud Variganti
"""

import os
import re
import sys
from pathlib import Path

import pytest

# ── Path Setup ────────────────────────────────────────────────────────────────
REPO_ROOT      = Path(__file__).parent.parent
TERRAFORM_DIR  = REPO_ROOT / "terraform"
ANSIBLE_DIR    = REPO_ROOT / "ansible"
SCRIPTS_DIR    = REPO_ROOT / "scripts"
MONITORING_DIR = REPO_ROOT / "monitoring"


# ── Terraform Tests ───────────────────────────────────────────────────────────

class TestAzureServersTerraform:

    def test_terraform_file_exists(self):
        assert (TERRAFORM_DIR / "azure_servers.tf").exists()

    def test_terraform_file_not_empty(self):
        content = (TERRAFORM_DIR / "azure_servers.tf").read_text(encoding="utf-8")
        assert len(content) > 200

    def test_has_terraform_block(self):
        content = (TERRAFORM_DIR / "azure_servers.tf").read_text(encoding="utf-8")
        assert "terraform {" in content

    def test_has_azurerm_provider(self):
        content = (TERRAFORM_DIR / "azure_servers.tf").read_text(encoding="utf-8")
        assert "hashicorp/azurerm" in content

    def test_has_resource_group(self):
        content = (TERRAFORM_DIR / "azure_servers.tf").read_text(encoding="utf-8")
        assert "azurerm_resource_group" in content

    def test_has_virtual_network(self):
        content = (TERRAFORM_DIR / "azure_servers.tf").read_text(encoding="utf-8")
        assert "azurerm_virtual_network" in content

    def test_has_windows_vm(self):
        content = (TERRAFORM_DIR / "azure_servers.tf").read_text(encoding="utf-8")
        assert "azurerm_windows_virtual_machine" in content

    def test_has_linux_vm(self):
        content = (TERRAFORM_DIR / "azure_servers.tf").read_text(encoding="utf-8")
        assert "azurerm_linux_virtual_machine" in content

    def test_windows_vm_is_2022(self):
        content = (TERRAFORM_DIR / "azure_servers.tf").read_text(encoding="utf-8")
        assert "2022" in content or "WindowsServer" in content

    def test_has_nsg(self):
        content = (TERRAFORM_DIR / "azure_servers.tf").read_text(encoding="utf-8")
        assert "azurerm_network_security_group" in content

    def test_has_recovery_services_vault(self):
        content = (TERRAFORM_DIR / "azure_servers.tf").read_text(encoding="utf-8")
        assert "azurerm_recovery_services_vault" in content

    def test_has_backup_policy(self):
        content = (TERRAFORM_DIR / "azure_servers.tf").read_text(encoding="utf-8")
        assert "azurerm_backup_policy_vm" in content

    def test_vms_enrolled_in_backup(self):
        content = (TERRAFORM_DIR / "azure_servers.tf").read_text(encoding="utf-8")
        assert "azurerm_backup_protected_vm" in content

    def test_has_log_analytics_workspace(self):
        content = (TERRAFORM_DIR / "azure_servers.tf").read_text(encoding="utf-8")
        assert "azurerm_log_analytics_workspace" in content

    def test_nsg_has_deny_all_rule(self):
        content = (TERRAFORM_DIR / "azure_servers.tf").read_text(encoding="utf-8")
        assert "Deny-All" in content or "Deny" in content

    def test_has_outputs(self):
        content = (TERRAFORM_DIR / "azure_servers.tf").read_text(encoding="utf-8")
        assert "output " in content

    def test_has_resource_tags(self):
        content = (TERRAFORM_DIR / "azure_servers.tf").read_text(encoding="utf-8")
        assert "tags = {" in content

    def test_no_hardcoded_passwords(self):
        content = (TERRAFORM_DIR / "azure_servers.tf").read_text(encoding="utf-8")
        # Password should reference a variable, not a literal
        assert 'admin_password = "' not in content or "var.admin_password" in content

    def test_has_variables(self):
        content = (TERRAFORM_DIR / "azure_servers.tf").read_text(encoding="utf-8")
        assert "variable " in content

    def test_disk_uses_premium_storage(self):
        content = (TERRAFORM_DIR / "azure_servers.tf").read_text(encoding="utf-8")
        assert "Premium_LRS" in content


# ── Windows Ansible Tests ─────────────────────────────────────────────────────

class TestWindowsAnsiblePlaybook:

    def test_windows_playbook_exists(self):
        assert (ANSIBLE_DIR / "windows_config.yml").exists()

    def test_windows_playbook_not_empty(self):
        content = (ANSIBLE_DIR / "windows_config.yml").read_text(encoding="utf-8")
        assert len(content) > 100

    def test_has_hosts(self):
        content = (ANSIBLE_DIR / "windows_config.yml").read_text(encoding="utf-8")
        assert "hosts:" in content

    def test_has_iis_installation(self):
        content = (ANSIBLE_DIR / "windows_config.yml").read_text(encoding="utf-8")
        assert "W3SVC" in content or "Web-Server" in content or "iis" in content.lower()

    def test_has_ad_domain_join(self):
        content = (ANSIBLE_DIR / "windows_config.yml").read_text(encoding="utf-8")
        assert "domain" in content.lower() or "AD" in content

    def test_has_windows_update(self):
        content = (ANSIBLE_DIR / "windows_config.yml").read_text(encoding="utf-8")
        assert "win_updates" in content or "windows_update" in content.lower()

    def test_has_security_tasks(self):
        content = (ANSIBLE_DIR / "windows_config.yml").read_text(encoding="utf-8")
        assert "security" in content.lower() or "firewall" in content.lower() or "smb" in content.lower()

    def test_has_tls_configuration(self):
        content = (ANSIBLE_DIR / "windows_config.yml").read_text(encoding="utf-8")
        assert "TLS" in content or "tls" in content.lower()

    def test_has_tags(self):
        content = (ANSIBLE_DIR / "windows_config.yml").read_text(encoding="utf-8")
        assert "tags:" in content

    def test_has_handlers(self):
        content = (ANSIBLE_DIR / "windows_config.yml").read_text(encoding="utf-8")
        assert "handlers:" in content


# ── Linux Ansible Tests ───────────────────────────────────────────────────────

class TestLinuxAnsiblePlaybook:

    def test_linux_playbook_exists(self):
        assert (ANSIBLE_DIR / "linux_config.yml").exists()

    def test_linux_playbook_not_empty(self):
        content = (ANSIBLE_DIR / "linux_config.yml").read_text(encoding="utf-8")
        assert len(content) > 100

    def test_has_become_true(self):
        content = (ANSIBLE_DIR / "linux_config.yml").read_text(encoding="utf-8")
        assert "become: true" in content

    def test_has_ssh_hardening(self):
        content = (ANSIBLE_DIR / "linux_config.yml").read_text(encoding="utf-8")
        assert "sshd_config" in content or "ssh" in content.lower()

    def test_has_firewall_configuration(self):
        content = (ANSIBLE_DIR / "linux_config.yml").read_text(encoding="utf-8")
        assert "firewalld" in content or "ufw" in content

    def test_has_ad_domain_join(self):
        content = (ANSIBLE_DIR / "linux_config.yml").read_text(encoding="utf-8")
        assert "realm" in content or "sssd" in content or "adcli" in content

    def test_has_package_management(self):
        content = (ANSIBLE_DIR / "linux_config.yml").read_text(encoding="utf-8")
        assert "yum" in content or "apt" in content

    def test_handles_rhel_and_ubuntu(self):
        content = (ANSIBLE_DIR / "linux_config.yml").read_text(encoding="utf-8")
        assert "RedHat" in content and "Debian" in content

    def test_has_ntp_configuration(self):
        content = (ANSIBLE_DIR / "linux_config.yml").read_text(encoding="utf-8")
        assert "chrony" in content or "ntp" in content.lower()

    def test_has_handlers(self):
        content = (ANSIBLE_DIR / "linux_config.yml").read_text(encoding="utf-8")
        assert "handlers:" in content


# ── Python Script Tests ───────────────────────────────────────────────────────

class TestServerHealthScript:

    def test_script_exists(self):
        assert (SCRIPTS_DIR / "server_health.py").exists()

    def test_script_has_cpu_check(self):
        content = (SCRIPTS_DIR / "server_health.py").read_text(encoding="utf-8")
        assert "cpu" in content.lower()

    def test_script_has_memory_check(self):
        content = (SCRIPTS_DIR / "server_health.py").read_text(encoding="utf-8")
        assert "memory" in content.lower() or "mem" in content.lower()

    def test_script_has_disk_check(self):
        content = (SCRIPTS_DIR / "server_health.py").read_text(encoding="utf-8")
        assert "disk" in content.lower()

    def test_script_has_service_check(self):
        content = (SCRIPTS_DIR / "server_health.py").read_text(encoding="utf-8")
        assert "service" in content.lower()

    def test_script_has_windows_services(self):
        content = (SCRIPTS_DIR / "server_health.py").read_text(encoding="utf-8")
        assert "W3SVC" in content or "windows" in content.lower()

    def test_script_has_linux_services(self):
        content = (SCRIPTS_DIR / "server_health.py").read_text(encoding="utf-8")
        assert "sshd" in content or "linux" in content.lower()

    def test_script_has_azure_support(self):
        content = (SCRIPTS_DIR / "server_health.py").read_text(encoding="utf-8")
        assert "azure" in content.lower()

    def test_script_has_aws_support(self):
        content = (SCRIPTS_DIR / "server_health.py").read_text(encoding="utf-8")
        assert "boto3" in content or "aws" in content.lower()

    def test_script_has_argparse(self):
        content = (SCRIPTS_DIR / "server_health.py").read_text(encoding="utf-8")
        assert "argparse" in content

    def test_script_line_count(self):
        lines = (SCRIPTS_DIR / "server_health.py").read_text(encoding="utf-8").splitlines()
        assert len(lines) >= 80, f"server_health.py should be 80+ lines, found {len(lines)}"


class TestCostOptimiserScript:

    def test_script_exists(self):
        assert (SCRIPTS_DIR / "cloud_cost_optimiser.py").exists()

    def test_script_checks_idle_vms(self):
        content = (SCRIPTS_DIR / "cloud_cost_optimiser.py").read_text(encoding="utf-8")
        assert "idle" in content.lower()

    def test_script_checks_unattached_disks(self):
        content = (SCRIPTS_DIR / "cloud_cost_optimiser.py").read_text(encoding="utf-8")
        assert "unattached" in content.lower() or "disk" in content.lower()

    def test_script_checks_snapshots(self):
        content = (SCRIPTS_DIR / "cloud_cost_optimiser.py").read_text(encoding="utf-8")
        assert "snapshot" in content.lower()

    def test_script_has_azure_support(self):
        content = (SCRIPTS_DIR / "cloud_cost_optimiser.py").read_text(encoding="utf-8")
        assert "azure" in content.lower()

    def test_script_has_aws_support(self):
        content = (SCRIPTS_DIR / "cloud_cost_optimiser.py").read_text(encoding="utf-8")
        assert "boto3" in content or "aws" in content.lower()

    def test_script_has_recommendations(self):
        content = (SCRIPTS_DIR / "cloud_cost_optimiser.py").read_text(encoding="utf-8")
        assert "recommendation" in content.lower()

    def test_script_line_count(self):
        lines = (SCRIPTS_DIR / "cloud_cost_optimiser.py").read_text(encoding="utf-8").splitlines()
        assert len(lines) >= 60, f"cloud_cost_optimiser.py should be 60+ lines, found {len(lines)}"


# ── Monitoring Tests ──────────────────────────────────────────────────────────

class TestServerAlerts:

    def test_alerts_file_exists(self):
        assert (MONITORING_DIR / "server-alerts.yaml").exists()

    def test_alerts_has_server_down_rule(self):
        content = (MONITORING_DIR / "server-alerts.yaml").read_text(encoding="utf-8")
        assert "ServerDown" in content or "server" in content.lower()

    def test_alerts_has_cpu_rule(self):
        content = (MONITORING_DIR / "server-alerts.yaml").read_text(encoding="utf-8")
        assert "CPU" in content or "cpu" in content.lower()

    def test_alerts_has_memory_rule(self):
        content = (MONITORING_DIR / "server-alerts.yaml").read_text(encoding="utf-8")
        assert "memory" in content.lower() or "Memory" in content

    def test_alerts_has_disk_rule(self):
        content = (MONITORING_DIR / "server-alerts.yaml").read_text(encoding="utf-8")
        assert "disk" in content.lower() or "Disk" in content

    def test_alerts_has_windows_rules(self):
        content = (MONITORING_DIR / "server-alerts.yaml").read_text(encoding="utf-8")
        assert "windows" in content.lower() or "Windows" in content

    def test_alerts_has_backup_rule(self):
        content = (MONITORING_DIR / "server-alerts.yaml").read_text(encoding="utf-8")
        assert "backup" in content.lower() or "Backup" in content

    def test_alerts_has_patch_rule(self):
        content = (MONITORING_DIR / "server-alerts.yaml").read_text(encoding="utf-8")
        assert "patch" in content.lower() or "Patch" in content

    def test_alerts_has_severity_labels(self):
        content = (MONITORING_DIR / "server-alerts.yaml").read_text(encoding="utf-8")
        assert "severity:" in content


# ── Repository Structure Tests ────────────────────────────────────────────────

class TestRepositoryStructure:

    def test_readme_exists(self):
        assert (REPO_ROOT / "README.md").exists()

    def test_gitignore_exists(self):
        assert (REPO_ROOT / ".gitignore").exists()

    def test_terraform_dir_exists(self):
        assert TERRAFORM_DIR.is_dir()

    def test_ansible_dir_exists(self):
        assert ANSIBLE_DIR.is_dir()

    def test_scripts_dir_exists(self):
        assert SCRIPTS_DIR.is_dir()

    def test_monitoring_dir_exists(self):
        assert MONITORING_DIR.is_dir()

    def test_readme_mentions_windows_server(self):
        content = (REPO_ROOT / "README.md").read_text(encoding="utf-8")
        assert "Windows Server" in content or "windows" in content.lower()

    def test_readme_mentions_azure(self):
        content = (REPO_ROOT / "README.md").read_text(encoding="utf-8")
        assert "Azure" in content

    def test_readme_mentions_active_directory(self):
        content = (REPO_ROOT / "README.md").read_text(encoding="utf-8")
        assert "Active Directory" in content or "Entra" in content

    def test_readme_mentions_itil(self):
        content = (REPO_ROOT / "README.md").read_text(encoding="utf-8")
        assert "ITIL" in content
