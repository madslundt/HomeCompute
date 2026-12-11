{
  config,
  lib,
  ...
}:
let
  cfg = config.homecompute.secrets;
in
{
  options.homecompute.secrets = {
    enable = lib.mkEnableOption "sops-nix secrets for home-core";

    defaultSopsFile = lib.mkOption {
      type = lib.types.nullOr lib.types.path;
      default = null;
      description = "Encrypted SOPS file for this host.";
    };

    ageKeyFile = lib.mkOption {
      type = lib.types.str;
      default = "/var/lib/sops-nix/key.txt";
      description = "Persistent age identity installed outside the Nix store.";
    };
  };

  config = lib.mkIf cfg.enable (
    lib.mkMerge [
      {
        assertions = [
          {
            assertion = cfg.defaultSopsFile != null;
            message = "homecompute.secrets.defaultSopsFile must reference an encrypted file";
          }
        ];
      }

      (lib.mkIf (cfg.defaultSopsFile != null) {
        sops = {
          defaultSopsFile = cfg.defaultSopsFile;
          validateSopsFiles = true;
          age = {
            keyFile = cfg.ageKeyFile;
            generateKey = false;
          };

          secrets = {
            "paperclip/environment" = {
              sopsFile = ../../secrets/paperclip.sops.yaml;
              key = "paperclip/environment";
              mode = "0400";
            };
            # Complete dotenv document: decrypted only at activation, never
            # interpolated into the Nix store. Compose reads it with --env-file.
            "books_importer/environment" = {
              mode = "0400";
            };
            # Compose reads this dotenv document separately so the Inbox
            # webhook ID never enters the Nix store or tracked env template.
            "automation/inbox-webhook-env" = {
              sopsFile = ../../secrets/notification-inbox.sops.yaml;
              key = "automation/inbox-webhook-env";
              group = "homecompute-secrets";
              mode = "0440";
            };
            "automation/ai-automation-workflow-token" = {
              sopsFile = ../../secrets/ai-automation-manager.sops.yaml;
              key = "automation/ai-automation-workflow-token";
              group = "homecompute-secrets";
              mode = "0440";
            };
            "automation/ai-automation-username" = {
              sopsFile = ../../secrets/ai-automation-manager.sops.yaml;
              key = "automation/ai-automation-username";
              group = "homecompute-secrets";
              mode = "0440";
            };
            "automation/ai-automation-password" = {
              sopsFile = ../../secrets/ai-automation-manager.sops.yaml;
              key = "automation/ai-automation-password";
              group = "homecompute-secrets";
              mode = "0440";
            };
            "control-plane/compute-api-key" = {
              group = "homecompute-secrets";
              mode = "0440";
            };
            "control-plane/litellm-master-key" = {
              group = "homecompute-secrets";
              mode = "0440";
            };
            "control-plane/litellm-salt-key" = {
              group = "homecompute-secrets";
              mode = "0440";
            };
            "control-plane/hetzner-inference-token" = {
              group = "homecompute-secrets";
              mode = "0440";
            };
            "control-plane/n8n-mcp-token" = {
              group = "homecompute-secrets";
              mode = "0440";
            };
            "control-plane/postgres-admin-password" = {
              group = "homecompute-secrets";
              mode = "0440";
            };
            "control-plane/postgres-app-password" = {
              group = "homecompute-secrets";
              mode = "0440";
            };
            "android/portal-token" = {
              owner = "homecompute-openclaw";
              group = "homecompute-openclaw";
              mode = "0400";
            };
            "android/n8n-webhook-token" = {
              mode = "0400";
            };
            "open-webui/litellm-api-key" = {
              group = "homecompute-secrets";
              mode = "0440";
            };
            "open-webui/webui-secret-key" = {
              group = "homecompute-secrets";
              mode = "0440";
            };
            "opencode/server-password" = {
              sopsFile = ../../secrets/opencode.sops.yaml;
              key = "server-password";
              owner = "agent";
              mode = "0400";
            };
          } // lib.optionalAttrs (
            config.homecompute.backups.enable
            || config.homecompute.nasRecoveryBackup.enable
            || config.homecompute.agentsVm.localBootstrapBackup.enable
          ) {
            "restic/password" = {
              mode = "0400";
            };
          } // lib.optionalAttrs config.homecompute.backups.enable {
            "restic/hetzner/password" = {
              mode = "0400";
            };
            "restic/hetzner/ssh-key" = {
              mode = "0400";
            };
          } // lib.optionalAttrs config.homecompute.immich.enable {
            "immich/database-password" = {
              mode = "0400";
            };
          } // lib.optionalAttrs config.homecompute.immich.synologyMount.enable {
            "immich/synology-smb-credentials" = {
              sopsFile = ../../secrets/synology-immich.sops.yaml;
              mode = "0400";
            };
          } // lib.optionalAttrs (config.homecompute.immich.enable && config.homecompute.immich.importEnabled) {
            "immich/import-api-key" = {
              mode = "0400";
            };
          };
        };
      })
    ]
  );
}
