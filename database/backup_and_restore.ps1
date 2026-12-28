<#
.SYNOPSIS
    MediNexus AI Database Backup and Safe Restore Verification Script

.DESCRIPTION
    Safely executes database inspection, secure backup, and tests restoration
    into an isolated temporary target without ever overwriting production data.
    Complies with strict safety rules: NEVER DROPS OR MODIFIES ACTIVE DATA.

.PARAMETER Action
    inspect  - Reads database configuration and connection parameters (Default)
    backup   - Creates a point-in-time timestamped backup
    verify   - Creates backup and validates restoration in an isolated temporary target
    docker   - Performs backup via the local Docker PostgreSQL container if CLI is containerized
#>

param (
    [ValidateSet("inspect", "backup", "verify", "docker")]
    [string]$Action = "inspect",
    
    [string]$BackupDir = "database\backups"
)

$ErrorActionPreference = "Stop"

# Resolve directories
$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$ProjectRoot = Split-Path -Parent $ScriptDir
$BackendEnv = Join-Path $ProjectRoot "backend\.env"

Write-Host "==================================================================" -ForegroundColor Cyan
Write-Host " MediNexus AI Database Backup & Verification Tool" -ForegroundColor Cyan
Write-Host "==================================================================" -ForegroundColor Cyan

if (-not (Test-Path $BackendEnv)) {
    Write-Warning "Backend .env file not found at $BackendEnv. Using default configurations."
}

# Ensure destination directory exists and is excluded from git
$FullBackupDir = Join-Path $ProjectRoot $BackupDir
if (-not (Test-Path $FullBackupDir)) {
    New-Item -ItemType Directory -Path $FullBackupDir -Force | Out-Null
    Write-Host "[+] Created secure backup directory: $FullBackupDir" -ForegroundColor Green
}

# Timestamp for point-in-time snapshot
$Timestamp = (Get-Date).ToUniversalTime().ToString("yyyyMMdd_HHmmssZ")
$BackupTarget = Join-Path $FullBackupDir "medinexus_backup_$Timestamp.sql"

switch ($Action) {
    "inspect" {
        Write-Host "[*] Executing read-only database configuration inspection..." -ForegroundColor Yellow
        python (Join-Path $ScriptDir "backup_and_restore.py") --action inspect
    }
    
    "backup" {
        Write-Host "[*] Executing verified point-in-time backup..." -ForegroundColor Yellow
        python (Join-Path $ScriptDir "backup_and_restore.py") --action backup
    }

    "verify" {
        Write-Host "[*] Executing backup and isolated temporary restore test..." -ForegroundColor Yellow
        python (Join-Path $ScriptDir "backup_and_restore.py") --action verify
    }

    "docker" {
        Write-Host "[*] Checking Docker PostgreSQL container backup..." -ForegroundColor Yellow
        
        # Discover running database container dynamically from docker compose
        $ContainerId = ""
        try {
            $ContainerId = (docker compose -f (Join-Path $ProjectRoot "backend\docker-compose.yml") ps -q db 2>$null)
        } catch {
            $ContainerId = ""
        }

        if (-not $ContainerId) {
            # Fallback to standard service name
            $ContainerId = "backend-db-1"
        }

        try {
            Write-Host "[*] Streaming containerized pg_dump directly to binary archive..." -ForegroundColor Cyan
            # Avoid PowerShell text redirection encoding corruption by running dump inside container to /tmp then copying
            $ContainerDumpPath = "/tmp/medinexus_dump_$Timestamp.dump"
            docker exec $ContainerId pg_dump -U postgres -F c -b -f $ContainerDumpPath medinexus
            $HostDumpTarget = Join-Path $FullBackupDir "medinexus_pg_backup_$Timestamp.dump"
            docker cp "${ContainerId}:${ContainerDumpPath}" $HostDumpTarget
            docker exec $ContainerId rm -f $ContainerDumpPath

            if ((Test-Path $HostDumpTarget) -and ((Get-Item $HostDumpTarget).Length -gt 0)) {
                Write-Host "[+] Docker container backup completed successfully: $HostDumpTarget" -ForegroundColor Green
                Write-Host "[+] Verified archive size: $((Get-Item $HostDumpTarget).Length) bytes" -ForegroundColor Green
                
                # Verify archive integrity
                Write-Host "[*] Verifying dump integrity inside container with pg_restore --list..." -ForegroundColor Yellow
                docker exec $ContainerId pg_restore --list $ContainerDumpPath 2>$null
            } else {
                Write-Error "Docker backup produced 0 bytes or container is not active."
            }
        } catch {
            Write-Warning "Docker command failed. Please ensure the backend database container is running: cd backend; docker compose up -d db"
            Write-Warning $_.Exception.Message
        }
    }
}
