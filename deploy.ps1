Param(
  [string]$User = "pi",
  [string]$Host = "192.168.101.230",
  [string]$Dest = "/home/pi/smart_alarm_project"
)

$Target = "$User@$Host"

ssh $Target "mkdir -p $Dest/photos"
scp sensor_real.py app_mqtt.py setup.sh "${Target}:${Dest}/"
if (Test-Path photos) {
  scp -r photos "${Target}:${Dest}/"
}

ssh $Target "cd $Dest && bash setup.sh"
Write-Host "Deploy selesai ke ${Target}:${Dest}"
