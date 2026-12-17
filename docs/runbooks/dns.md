# DNS cutover runbook

The domain is registered elsewhere. Terraform creates the Route 53 zone and the ACM certificate;
you point the registrar at Route 53.

1. Apply the `dns` module first so the zone exists:
   `terraform apply -target=module.dns.aws_route53_zone.this`
2. Read the four name servers: `terraform output name_servers`
3. At the registrar, replace the domain's name servers with those four values (no trailing dots if
   the form rejects them). Leave DS records empty (no DNSSEC).
4. Wait for propagation (minutes to hours): `dig NS <domain> +short` must list the Route 53 servers.
5. Run the full `terraform apply`. The certificate validation step waits until ACM sees the DNS
   records (up to about 30 minutes). If it times out, re-run apply after propagation.
6. CloudFront deployment takes 5 to 15 minutes. Check `https://<domain>` and `https://www.<domain>`.

SES DKIM records (C5) live in the same zone, so they validate automatically after step 4.
