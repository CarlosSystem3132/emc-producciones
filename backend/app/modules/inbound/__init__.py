"""Módulo `inbound`: correo entrante del buzón central EMC (`docs/04` §1.4, §4.3).

n8n solo transporta el correo (`docs/06` AF-03B): lo recoge por IMAP y lo
entrega en `/v1/internal/inbound/ingest`. La correlación con empresas, leads y
ejecutivos vive aquí, nunca en n8n.
"""
