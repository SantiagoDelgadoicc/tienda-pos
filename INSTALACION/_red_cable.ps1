# Configura la tarjeta de red por CABLE con una direccion fija, y la vigila.
#
# Por que fija y no automatica: en un cable directo entre dos PC no hay router que
# reparta direcciones. Windows acabaria inventandose una (169.254.x.x), tardaria casi
# un minuto en hacerlo y cambiaria cada vez. Con direcciones fijas, el enlace esta
# listo en cuanto arranca Windows y el numero nunca cambia, que es lo que permite
# "encender y trabajar".
#
# Por que ademas se vigila (fase 28): el 2026-10-21 el PC 2 amanecio con 169.254.x.x y
# la caja 2 no pudo vender. Algo -casi seguro una actualizacion de Windows o del
# controlador de la tarjeta- le borro la direccion fija y la dejo en automatica. Por eso:
#   1. Al poner la direccion se APAGA la automatica (DHCP) de forma explicita.
#   2. Con -Proteger, el script se copia a ProgramData y deja una tarea de Windows que,
#      al encender y cada 10 minutos, comprueba la direccion y la repone si falta.
#      La tarjeta se reconoce por su MAC, que no cambia aunque Windows la reinstale
#      con otro nombre ("Ethernet 2").
#
# Uso:
#   _red_cable.ps1 -Ip 192.168.50.1                  pone la direccion (lo de siempre)
#   _red_cable.ps1 -Ip 192.168.50.1 -Proteger        y deja la tarea que la vigila
#   _red_cable.ps1 -Ip 192.168.50.1 -Simular         dice lo que haria, sin tocar nada
#   _red_cable.ps1 -Ip ... -Mac AA-BB-.. -Vigilar    lo que ejecuta la tarea (sin ventanas)
#
# Para quitar la tarea:  schtasks /delete /tn "Punto y Fama - Vigilar red" /f

param(
    [Parameter(Mandatory = $true)][string]$Ip,
    [int]$Prefijo = 24,
    [string]$Mac = '',
    [switch]$Proteger,
    [switch]$Vigilar,
    [switch]$Simular
)

$ErrorActionPreference = 'Stop'

$NOMBRE_TAREA = 'Punto y Fama - Vigilar red'
$CARPETA = Join-Path $env:ProgramData 'PuntoYFama\red'
$REGISTRO = Join-Path $CARPETA 'vigilar.log'

function Escribir($texto, $color = 'Gray') {
    if (-not $Vigilar) { Write-Host $texto -ForegroundColor $color }
}

function Anotar($texto) {
    # Solo la tarea anota, y solo cuando hace algo o algo falla: un registro que crece
    # cada 10 minutos sin decir nada no lo lee nadie.
    if (-not $Vigilar -or $Simular) { return }
    try {
        if (-not (Test-Path -LiteralPath $CARPETA)) { New-Item -ItemType Directory -Path $CARPETA | Out-Null }
        if ((Test-Path -LiteralPath $REGISTRO) -and (Get-Item -LiteralPath $REGISTRO).Length -gt 200KB) {
            Move-Item -LiteralPath $REGISTRO -Destination "$REGISTRO.anterior" -Force
        }
        Add-Content -LiteralPath $REGISTRO -Value ("{0}  {1}" -f (Get-Date -Format 'yyyy-MM-dd HH:mm:ss'), $texto)
    } catch { }
}

function Buscar-Tarjeta {
    # Por MAC si se conoce: es lo unico que no cambia si Windows reinstala la tarjeta.
    if ($Mac -ne '') {
        $porMac = @(Get-NetAdapter -Physical -ErrorAction SilentlyContinue | Where-Object { $_.MacAddress -eq $Mac })
        if ($porMac.Count -ge 1) { return $porMac[0] }
    }
    # Se descartan las inalambricas: el aparatito USB de wifi tambien es "fisico".
    $tarjetas = @(Get-NetAdapter -Physical -ErrorAction SilentlyContinue | Where-Object {
        $_.InterfaceDescription -notmatch 'Wireless|Wi-Fi|WiFi|802\.11|WLAN' -and
        $_.Name -notmatch 'Wi-Fi|Wireless'
    })
    if ($tarjetas.Count -eq 1) { return $tarjetas[0] }
    if ($tarjetas.Count -eq 0) { return $null }
    if ($Vigilar) {
        # Sin pantalla no se puede preguntar. Mejor no tocar nada que tocar la equivocada.
        Anotar ("Hay {0} tarjetas por cable y ninguna con la MAC {1}: no se toca nada." -f $tarjetas.Count, $Mac)
        return $null
    }
    Escribir ""
    Escribir "  Hay varias tarjetas por cable:" 'Yellow'
    for ($i = 0; $i -lt $tarjetas.Count; $i++) {
        $t = $tarjetas[$i]
        Escribir ("    {0} = {1}   [{2}]   estado: {3}" -f ($i + 1), $t.Name, $t.InterfaceDescription, $t.Status)
    }
    Escribir ""
    $n = Read-Host "  Escribe el numero de la que tiene el cable conectado"
    $idx = 0
    if (-not [int]::TryParse($n, [ref]$idx) -or $idx -lt 1 -or $idx -gt $tarjetas.Count) {
        Escribir "  Numero no valido." 'Red'
        return $null
    }
    return $tarjetas[$idx - 1]
}

function Esta-Bien($tarjeta) {
    # Se mira la configuracion GUARDADA, no la activa: con el cable suelto la direccion
    # activa desaparece aunque la fija siga bien puesta, y no hay que "arreglar" eso.
    $interfaz = Get-NetIPInterface -InterfaceIndex $tarjeta.ifIndex -AddressFamily IPv4 -ErrorAction SilentlyContinue
    if ($null -eq $interfaz -or $interfaz.Dhcp -ne 'Disabled') { return $false }
    $guardada = @(Get-NetIPAddress -InterfaceIndex $tarjeta.ifIndex -AddressFamily IPv4 -PolicyStore PersistentStore -ErrorAction SilentlyContinue |
        Where-Object { $_.IPAddress -eq $Ip -and $_.PrefixLength -eq $Prefijo })
    if ($guardada.Count -ge 1) { return $true }
    # Por si Windows no la ensena en la guardada: la activa puesta a mano tambien vale.
    # Reponer sin necesidad cortaria la red un instante cada 10 minutos, en plena venta.
    $activa = @(Get-NetIPAddress -InterfaceIndex $tarjeta.ifIndex -AddressFamily IPv4 -ErrorAction SilentlyContinue |
        Where-Object { $_.IPAddress -eq $Ip -and $_.PrefixLength -eq $Prefijo -and $_.PrefixOrigin -eq 'Manual' })
    return ($activa.Count -ge 1)
}

function Poner-Direccion($tarjeta) {
    $indice = $tarjeta.ifIndex
    # Lo que fallo el 2026-10-21: la automatica seguia encendida y termino ganando.
    Set-NetIPInterface -InterfaceIndex $indice -AddressFamily IPv4 -Dhcp Disabled
    Remove-NetIPAddress -InterfaceIndex $indice -AddressFamily IPv4 -Confirm:$false -ErrorAction SilentlyContinue
    Remove-NetRoute -InterfaceIndex $indice -AddressFamily IPv4 -Confirm:$false -ErrorAction SilentlyContinue
    # Sin puerta de enlace a proposito: este cable une los dos PC y nada mas. Poner una
    # haria que Windows intentara salir a internet por aqui y rompiera el wifi.
    New-NetIPAddress -InterfaceIndex $indice -IPAddress $Ip -PrefixLength $Prefijo | Out-Null
    try {
        # Red privada, o el cortafuegos bloquea aunque haya regla.
        Set-NetConnectionProfile -InterfaceIndex $indice -NetworkCategory Private -ErrorAction Stop
        Escribir "  Red marcada como privada." 'Gray'
    } catch {
        # Windows a veces tarda en clasificar una red recien creada. No es fatal.
        Escribir "  (No se pudo marcar como privada todavia; se reintentara al reiniciar.)" 'DarkGray'
    }
}

function Instalar-Vigilancia($tarjeta) {
    $destino = Join-Path $CARPETA '_red_cable.ps1'
    $argumentos = '-NoProfile -NonInteractive -ExecutionPolicy Bypass -WindowStyle Hidden -File "{0}" -Ip {1} -Prefijo {2} -Mac {3} -Vigilar' -f $destino, $Ip, $Prefijo, $tarjeta.MacAddress
    if ($Simular) {
        Escribir "  [simulado] copiaria este script a $destino" 'Yellow'
        Escribir "  [simulado] crearia la tarea '$NOMBRE_TAREA' como SYSTEM:" 'Yellow'
        Escribir "             al encender y cada 10 minutos: powershell.exe $argumentos" 'Yellow'
        return
    }
    if (-not (Test-Path -LiteralPath $CARPETA)) { New-Item -ItemType Directory -Path $CARPETA | Out-Null }
    # La tarea corre como SYSTEM: el script que ejecuta no puede quedar donde un usuario
    # normal lo pueda cambiar. Solo SYSTEM y Administradores escriben; los demas, leer.
    # Con los SID y no con los nombres, que en un Windows en castellano son otros.
    & icacls.exe $CARPETA /inheritance:r /grant:r '*S-1-5-18:(OI)(CI)F' '*S-1-5-32-544:(OI)(CI)F' '*S-1-5-32-545:(OI)(CI)RX' | Out-Null
    Copy-Item -LiteralPath $PSCommandPath -Destination $destino -Force

    $accion = New-ScheduledTaskAction -Execute 'powershell.exe' -Argument $argumentos
    $alEncender = New-ScheduledTaskTrigger -AtStartup
    $alEncender.Delay = 'PT30S'
    $cadaRato = New-ScheduledTaskTrigger -Once -At (Get-Date).AddMinutes(1) `
        -RepetitionInterval (New-TimeSpan -Minutes 10) -RepetitionDuration (New-TimeSpan -Days 3650)
    $quien = New-ScheduledTaskPrincipal -UserId 'SYSTEM' -LogonType ServiceAccount -RunLevel Highest
    $ajustes = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries `
        -StartWhenAvailable -MultipleInstances IgnoreNew -ExecutionTimeLimit (New-TimeSpan -Minutes 2)
    Register-ScheduledTask -TaskName $NOMBRE_TAREA -Action $accion -Trigger @($alEncender, $cadaRato) `
        -Principal $quien -Settings $ajustes -Force | Out-Null
    Escribir "  Vigilancia instalada: al encender y cada 10 minutos se comprueba la direccion." 'Green'
    Escribir "  Si la repone, lo anota en $REGISTRO" 'Gray'
}

# ======================================================================================

if ($Vigilar) {
    try {
        $tarjeta = Buscar-Tarjeta
        if ($null -eq $tarjeta) { exit 0 }
        if (Esta-Bien $tarjeta) { exit 0 }
        if ($Simular) { exit 0 }
        Poner-Direccion $tarjeta
        Anotar ("Direccion repuesta: {0} en '{1}' [{2}]. Se habia perdido." -f $Ip, $tarjeta.Name, $tarjeta.MacAddress)
    } catch {
        Anotar ("ERROR al vigilar la direccion {0}: {1}" -f $Ip, $_.Exception.Message)
        exit 1
    }
    exit 0
}

Escribir ""
Escribir "  Buscando la tarjeta de red por cable..." 'Cyan'
$elegida = Buscar-Tarjeta
if ($null -eq $elegida) {
    Escribir ""
    Escribir "  No encuentro la tarjeta de red por cable." 'Red'
    Escribir "  Comprueba que el cable este enchufado en los dos PC." 'Red'
    exit 1
}

Escribir ""
Escribir ("  Tarjeta: {0}   [{1}]   MAC {2}" -f $elegida.Name, $elegida.InterfaceDescription, $elegida.MacAddress) 'White'
Escribir ("  Estado del cable: {0}" -f $elegida.Status) 'White'

if ($elegida.Status -ne 'Up') {
    Escribir ""
    Escribir "  AVISO: esa tarjeta dice que el cable NO esta conectado." 'Yellow'
    Escribir "  Se va a configurar igualmente, pero revisa el cable en los dos PC." 'Yellow'
}

Escribir ""
if (Esta-Bien $elegida) {
    Escribir "  La direccion $Ip ya estaba bien puesta, y la automatica apagada." 'Green'
} elseif ($Simular) {
    Escribir "  [simulado] pondria la direccion $Ip/$Prefijo y apagaria la automatica (DHCP)." 'Yellow'
} else {
    Escribir "  Poniendo la direccion $Ip ..." 'Cyan'
    Poner-Direccion $elegida
    Escribir "  LISTO. Esta tarjeta tiene ahora la direccion $Ip" 'Green'
}

if ($Proteger) {
    Escribir ""
    Instalar-Vigilancia $elegida
}

Escribir ""
if (-not $Simular) {
    Get-NetIPAddress -InterfaceIndex $elegida.ifIndex -AddressFamily IPv4 |
        Select-Object InterfaceAlias, IPAddress, PrefixLength | Format-Table -AutoSize
}
exit 0
