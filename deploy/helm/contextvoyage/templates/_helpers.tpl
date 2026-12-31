{{- define "contextvoyage.name" -}}
{{- .Release.Name | trunc 50 | trimSuffix "-" -}}
{{- end -}}
{{- define "contextvoyage.image" -}}
{{ required "Set image.repository" .Values.image.repository }}:{{ required "Set image.tag" .Values.image.tag }}
{{- end -}}
{{- define "contextvoyage.labels" -}}
app.kubernetes.io/name: contextvoyage
app.kubernetes.io/instance: {{ .Release.Name }}
{{- end -}}
{{- define "contextvoyage.pod" -}}
automountServiceAccountToken: false
{{- with .Values.imagePullSecrets }}
imagePullSecrets: {{- toYaml . | nindent 2 }}
{{- end }}
securityContext:
  runAsNonRoot: true
  runAsUser: 10001
  runAsGroup: 10001
  fsGroup: 10001
  fsGroupChangePolicy: OnRootMismatch
  seccompProfile: {type: RuntimeDefault}
{{- end -}}
{{- define "contextvoyage.container" -}}
image: {{ include "contextvoyage.image" . }}
imagePullPolicy: {{ .Values.image.pullPolicy }}
securityContext:
  allowPrivilegeEscalation: false
  readOnlyRootFilesystem: true
  capabilities: {drop: [ALL]}
{{- end -}}
{{- define "contextvoyage.store" -}}
- name: CONTEXTVOYAGE_STORE
  valueFrom:
    secretKeyRef: {name: {{ .Values.store.secretName }}, key: url}
{{- end -}}
