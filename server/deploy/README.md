# Servidor no TrueNAS SCALE + Cloudflare Tunnel

```
AnkiMiner ──https──▶ ankiminer.brunosadam.com.br ──túnel──▶ tunnel ─▶ api ─▶ db
                       (Cloudflare)                          (app "ankiminer" no TrueNAS)
                                                              backup: pg_dump diário
```

Nenhuma porta é aberta no roteador: o container `tunnel` abre a conexão de dentro para fora.

## 1. Publicar a imagem

```bash
git tag server-v0.1.0
git push origin server-v0.1.0
```

O GitHub Actions roda os testes e publica `ghcr.io/bruno-fernands/ankiminer-server:0.1.0`
(acompanhe em *Actions* no GitHub). Na primeira vez, deixe a imagem pública para o TrueNAS
baixar sem login: GitHub → seu perfil → *Packages* → `ankiminer-server` → *Package settings* →
*Change visibility* → *Public*. Ela não tem nenhum segredo (o código já é público).

## 2. Dataset

Em *Datasets*, selecione `Armazenamento/configs` → *Add Dataset* → nome `ankiminer`,
preset **Generic**. Depois, em *System → Shell*:

```bash
mkdir /mnt/Armazenamento/configs/ankiminer/postgres /mnt/Armazenamento/configs/ankiminer/backups
```

## 3. Segredos

Gere dois valores (no seu PC ou no Shell do TrueNAS) e guarde-os num gerenciador de senhas:

```bash
openssl rand -hex 24      # CHANGE_ME_DB_PASSWORD (hex: não precisa escapar dentro da URL)
openssl rand -base64 48   # CHANGE_ME_SECRET_KEY (assina os logins; trocar desloga todo mundo)
```

## 4. Túnel na Cloudflare

1. [one.dash.cloudflare.com](https://one.dash.cloudflare.com) → *Networks* → *Tunnels* → *Create a tunnel* → *Cloudflared*.
2. Nome: `ankiminer`. Na tela de instalação, copie o token: o texto longo depois de `--token`
   em qualquer um dos comandos mostrados. Ele é o `CHANGE_ME_TUNNEL_TOKEN`.
3. Em *Public hostname* (ou *Routes*): subdomínio `ankiminer`, domínio `brunosadam.com.br`,
   tipo **HTTP**, URL **`api:8000`**.

## 5. App no TrueNAS

*Apps* → *Discover Apps* → menu ⋮ → **Install via YAML**. Nome: `ankiminer`. Cole o conteúdo de
`truenas.yaml` com os três `CHANGE_ME` trocados (a senha do banco aparece em três lugares).

Depois de subir, `https://ankiminer.brunosadam.com.br/health` deve responder `{"status":"ok"}`.

## 6. Primeiro convite

No *Shell* do TrueNAS:

```bash
sudo docker ps --format '{{.Names}}' | grep ankiminer           # o nome do container da api
sudo docker exec -it ix-ankiminer-api-1 ankiminer-admin invite   # use o nome que apareceu
```

No AnkiMiner: *Configurações → Conta → Tenho um convite*, servidor
`https://ankiminer.brunosadam.com.br`.

Outros comandos: `ankiminer-admin users`, `ankiminer-admin reset-password <usuário>`.

## 7. Snapshots

*Data Protection* → *Periodic Snapshot Tasks* → *Add*: dataset
`Armazenamento/configs/ankiminer`, diário, guardar 2 semanas. Os `pg_dump` em `backups/` são a
cópia garantidamente consistente; os snapshots protegem contra apagar a pasta por engano.

## Atualizar

1. `git tag server-v0.2.0 && git push origin server-v0.2.0` e espere o Actions terminar.
2. *Apps* → `ankiminer` → *Edit* → troque a versão em `image:` → *Save*.

As mudanças no banco (Alembic) rodam sozinhas quando a api sobe. Se der errado, volte a versão
antiga do `image:`: só funciona se a nova não tiver mudado o banco; nesse caso restaure um backup.

## Restaurar um backup

```bash
sudo docker exec -it ix-ankiminer-backup-1 sh -c \
  'pg_restore --clean --if-exists -d ankiminer /backups/ankiminer-AAAA-MM-DD.dump'
```

Os apps notam sozinhos que o servidor "voltou no tempo" e reenviam o que têm.

## Problemas

- **db não sobe com "permission denied"**: no dataset, *Edit Permissions* e dê a pasta
  `postgres` ao usuário de UID **999** (o usuário do Postgres dentro do container).
- **`/health` dá erro 502 ou 1033**: o túnel não acha a api. Confira se a URL na Cloudflare é
  `api:8000` (nome do serviço do YAML, sem `https`).
- **Logs**: *Apps* → `ankiminer` → *Workloads* → ícone de logs de cada container.
