# Минимальные права для бэкенда gps-system: только чтение секретов БД.
path "secret/data/gps-system/database" {
  capabilities = ["read"]
}
