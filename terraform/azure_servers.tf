###############################################################################
# nigel-wright-server-cloud-poc — azure_servers.tf
# Windows Server 2022 + Linux VMs with AD integration and Azure Backup
###############################################################################

terraform {
  required_version = ">= 1.5.0"
  required_providers {
    azurerm = {
      source  = "hashicorp/azurerm"
      version = "~> 3.80"
    }
    random = {
      source  = "hashicorp/random"
      version = "~> 3.5"
    }
  }
}

provider "azurerm" {
  features {
    resource_group {
      prevent_deletion_if_contains_resources = false
    }
    key_vault {
      purge_soft_delete_on_destroy = false
    }
  }
}

###############################################################################
# Variables
###############################################################################

variable "environment" {
  description = "Environment tag (poc, dev, staging, prod)"
  type        = string
  default     = "poc"
}

variable "location" {
  description = "Azure region"
  type        = string
  default     = "uksouth"
}

variable "project_name" {
  description = "Project prefix for resource naming"
  type        = string
  default     = "nigel-wright"
}

variable "vm_size" {
  description = "Azure VM size"
  type        = string
  default     = "Standard_B2ms"
}

variable "admin_username" {
  description = "VM administrator username"
  type        = string
  default     = "infraadmin"
}

variable "admin_password" {
  description = "VM administrator password (Windows + Linux)"
  type        = string
  sensitive   = true
}

variable "domain_name" {
  description = "Active Directory domain name"
  type        = string
  default     = "corp.local"
}

variable "trusted_management_ips" {
  description = "Trusted IP ranges for management access (SSH/RDP)"
  type        = list(string)
  default     = ["10.0.0.0/8"]
}

###############################################################################
# Resource Group
###############################################################################

resource "azurerm_resource_group" "main" {
  name     = "${var.project_name}-poc-rg"
  location = var.location

  tags = {
    Project     = var.project_name
    Environment = var.environment
    ManagedBy   = "terraform"
    Owner       = "sai-kiran"
    CostCenter  = "infrastructure"
  }
}

###############################################################################
# Virtual Network
###############################################################################

resource "azurerm_virtual_network" "main" {
  name                = "${var.project_name}-vnet"
  address_space       = ["10.0.0.0/16"]
  location            = azurerm_resource_group.main.location
  resource_group_name = azurerm_resource_group.main.name

  dns_servers = []  # Use Azure-provided DNS (then AD DNS after DC is up)

  tags = { Name = "${var.project_name}-vnet" }
}

resource "azurerm_subnet" "management" {
  name                 = "ManagementSubnet"
  resource_group_name  = azurerm_resource_group.main.name
  virtual_network_name = azurerm_virtual_network.main.name
  address_prefixes     = ["10.0.1.0/24"]
}

resource "azurerm_subnet" "workload" {
  name                 = "WorkloadSubnet"
  resource_group_name  = azurerm_resource_group.main.name
  virtual_network_name = azurerm_virtual_network.main.name
  address_prefixes     = ["10.0.2.0/24"]
}

###############################################################################
# Network Security Groups
###############################################################################

resource "azurerm_network_security_group" "management" {
  name                = "${var.project_name}-management-nsg"
  location            = azurerm_resource_group.main.location
  resource_group_name = azurerm_resource_group.main.name

  security_rule {
    name                       = "Allow-RDP-Trusted"
    priority                   = 100
    direction                  = "Inbound"
    access                     = "Allow"
    protocol                   = "Tcp"
    source_port_range          = "*"
    destination_port_range     = "3389"
    source_address_prefixes    = var.trusted_management_ips
    destination_address_prefix = "*"
  }

  security_rule {
    name                       = "Allow-SSH-Trusted"
    priority                   = 110
    direction                  = "Inbound"
    access                     = "Allow"
    protocol                   = "Tcp"
    source_port_range          = "*"
    destination_port_range     = "22"
    source_address_prefixes    = var.trusted_management_ips
    destination_address_prefix = "*"
  }

  security_rule {
    name                       = "Allow-WinRM-Internal"
    priority                   = 120
    direction                  = "Inbound"
    access                     = "Allow"
    protocol                   = "Tcp"
    source_port_range          = "*"
    destination_port_range     = "5986"
    source_address_prefix      = "10.0.0.0/16"
    destination_address_prefix = "*"
  }

  security_rule {
    name                       = "Deny-All-Inbound"
    priority                   = 4096
    direction                  = "Inbound"
    access                     = "Deny"
    protocol                   = "*"
    source_port_range          = "*"
    destination_port_range     = "*"
    source_address_prefix      = "*"
    destination_address_prefix = "*"
  }

  tags = { Name = "${var.project_name}-management-nsg" }
}

resource "azurerm_network_security_group" "workload" {
  name                = "${var.project_name}-workload-nsg"
  location            = azurerm_resource_group.main.location
  resource_group_name = azurerm_resource_group.main.name

  security_rule {
    name                       = "Allow-Management-Access"
    priority                   = 100
    direction                  = "Inbound"
    access                     = "Allow"
    protocol                   = "*"
    source_port_range          = "*"
    destination_port_range     = "*"
    source_address_prefix      = "10.0.1.0/24"
    destination_address_prefix = "*"
  }

  security_rule {
    name                       = "Allow-HTTPS-Internet"
    priority                   = 110
    direction                  = "Inbound"
    access                     = "Allow"
    protocol                   = "Tcp"
    source_port_range          = "*"
    destination_port_range     = "443"
    source_address_prefix      = "Internet"
    destination_address_prefix = "*"
  }

  security_rule {
    name                       = "Deny-All-Internet-Inbound"
    priority                   = 4096
    direction                  = "Inbound"
    access                     = "Deny"
    protocol                   = "*"
    source_port_range          = "*"
    destination_port_range     = "*"
    source_address_prefix      = "Internet"
    destination_address_prefix = "*"
  }

  tags = { Name = "${var.project_name}-workload-nsg" }
}

resource "azurerm_subnet_network_security_group_association" "management" {
  subnet_id                 = azurerm_subnet.management.id
  network_security_group_id = azurerm_network_security_group.management.id
}

resource "azurerm_subnet_network_security_group_association" "workload" {
  subnet_id                 = azurerm_subnet.workload.id
  network_security_group_id = azurerm_network_security_group.workload.id
}

###############################################################################
# Windows Server 2022 VM (Domain Controller / Application Server)
###############################################################################

resource "azurerm_network_interface" "windows_vm" {
  name                = "${var.project_name}-windows-nic"
  location            = azurerm_resource_group.main.location
  resource_group_name = azurerm_resource_group.main.name

  ip_configuration {
    name                          = "internal"
    subnet_id                     = azurerm_subnet.management.id
    private_ip_address_allocation = "Static"
    private_ip_address            = "10.0.1.10"
  }
}

resource "azurerm_windows_virtual_machine" "main" {
  name                = "${var.project_name}-win-vm"
  resource_group_name = azurerm_resource_group.main.name
  location            = azurerm_resource_group.main.location
  size                = var.vm_size
  admin_username      = var.admin_username
  admin_password      = var.admin_password
  computer_name       = "INFRA-WIN-01"

  network_interface_ids = [azurerm_network_interface.windows_vm.id]

  os_disk {
    caching              = "ReadWrite"
    storage_account_type = "Premium_LRS"
    disk_size_gb         = 128
  }

  source_image_reference {
    publisher = "MicrosoftWindowsServer"
    offer     = "WindowsServer"
    sku       = "2022-datacenter-azure-edition"
    version   = "latest"
  }

  # Enable WinRM for Ansible
  winrm_listener {
    protocol = "Http"
  }

  # Enable Azure AD login
  identity {
    type = "SystemAssigned"
  }

  tags = {
    Name   = "${var.project_name}-windows-server-2022"
    OS     = "WindowsServer2022"
    Role   = "domain-controller"
  }
}

# VM Extension — Install Active Directory Domain Services
resource "azurerm_virtual_machine_extension" "ad_ds" {
  name                 = "install-adds"
  virtual_machine_id   = azurerm_windows_virtual_machine.main.id
  publisher            = "Microsoft.Compute"
  type                 = "CustomScriptExtension"
  type_handler_version = "1.10"

  settings = jsonencode({
    commandToExecute = join(";", [
      "powershell -Command \"Install-WindowsFeature -Name AD-Domain-Services -IncludeManagementTools\"",
      "powershell -Command \"Install-WindowsFeature -Name DNS -IncludeManagementTools\"",
      "powershell -Command \"Import-Module ADDSDeployment\"",
    ])
  })

  tags = { Name = "ad-ds-install" }
}

###############################################################################
# Linux VM (Ubuntu 22.04 — domain-joined workload node)
###############################################################################

resource "azurerm_network_interface" "linux_vm" {
  name                = "${var.project_name}-linux-nic"
  location            = azurerm_resource_group.main.location
  resource_group_name = azurerm_resource_group.main.name

  ip_configuration {
    name                          = "internal"
    subnet_id                     = azurerm_subnet.workload.id
    private_ip_address_allocation = "Dynamic"
  }
}

resource "azurerm_linux_virtual_machine" "main" {
  name                = "${var.project_name}-linux-vm"
  resource_group_name = azurerm_resource_group.main.name
  location            = azurerm_resource_group.main.location
  size                = var.vm_size
  admin_username      = var.admin_username

  network_interface_ids = [azurerm_network_interface.linux_vm.id]

  admin_ssh_key {
    username   = var.admin_username
    public_key = file("~/.ssh/id_rsa.pub")
  }

  os_disk {
    caching              = "ReadWrite"
    storage_account_type = "Premium_LRS"
    disk_size_gb         = 64
  }

  source_image_reference {
    publisher = "Canonical"
    offer     = "0001-com-ubuntu-server-jammy"
    sku       = "22_04-lts-gen2"
    version   = "latest"
  }

  identity {
    type = "SystemAssigned"
  }

  custom_data = base64encode(<<-EOF
    #!/bin/bash
    apt-get update -y
    apt-get install -y python3 python3-pip realmd sssd sssd-tools adcli \
      libnss-sss libpam-sss packagekit samba-common-bin oddjob oddjob-mkhomedir
    systemctl enable ssh
  EOF
  )

  tags = {
    Name = "${var.project_name}-ubuntu-2204"
    OS   = "Ubuntu2204"
    Role = "workload-node"
  }
}

###############################################################################
# Azure Backup — Recovery Services Vault
###############################################################################

resource "azurerm_recovery_services_vault" "main" {
  name                = "${var.project_name}-rsv"
  location            = azurerm_resource_group.main.location
  resource_group_name = azurerm_resource_group.main.name
  sku                 = "Standard"
  soft_delete_enabled = true

  tags = { Name = "${var.project_name}-recovery-vault" }
}

resource "azurerm_backup_policy_vm" "daily" {
  name                = "${var.project_name}-daily-backup-policy"
  resource_group_name = azurerm_resource_group.main.name
  recovery_vault_name = azurerm_recovery_services_vault.main.name

  timezone = "UTC"

  backup {
    frequency = "Daily"
    time      = "02:00"
  }

  retention_daily {
    count = 30
  }

  retention_weekly {
    count    = 12
    weekdays = ["Sunday"]
  }

  retention_monthly {
    count    = 6
    weekdays = ["Sunday"]
    weeks    = ["First"]
  }
}

# Enrol Windows VM in backup
resource "azurerm_backup_protected_vm" "windows" {
  resource_group_name = azurerm_resource_group.main.name
  recovery_vault_name = azurerm_recovery_services_vault.main.name
  source_vm_id        = azurerm_windows_virtual_machine.main.id
  backup_policy_id    = azurerm_backup_policy_vm.daily.id
}

# Enrol Linux VM in backup
resource "azurerm_backup_protected_vm" "linux" {
  resource_group_name = azurerm_resource_group.main.name
  recovery_vault_name = azurerm_recovery_services_vault.main.name
  source_vm_id        = azurerm_linux_virtual_machine.main.id
  backup_policy_id    = azurerm_backup_policy_vm.daily.id
}

###############################################################################
# Log Analytics Workspace for Azure Monitor
###############################################################################

resource "azurerm_log_analytics_workspace" "main" {
  name                = "${var.project_name}-law"
  location            = azurerm_resource_group.main.location
  resource_group_name = azurerm_resource_group.main.name
  sku                 = "PerGB2018"
  retention_in_days   = 30

  tags = { Name = "${var.project_name}-log-analytics" }
}

###############################################################################
# Outputs
###############################################################################

output "resource_group_name" {
  description = "Resource group name"
  value       = azurerm_resource_group.main.name
}

output "windows_vm_private_ip" {
  description = "Windows Server private IP"
  value       = azurerm_network_interface.windows_vm.private_ip_address
}

output "linux_vm_private_ip" {
  description = "Linux VM private IP"
  value       = azurerm_network_interface.linux_vm.private_ip_address
}

output "recovery_vault_id" {
  description = "Recovery Services Vault ID"
  value       = azurerm_recovery_services_vault.main.id
}

output "log_analytics_workspace_id" {
  description = "Log Analytics Workspace ID"
  value       = azurerm_log_analytics_workspace.main.workspace_id
}
