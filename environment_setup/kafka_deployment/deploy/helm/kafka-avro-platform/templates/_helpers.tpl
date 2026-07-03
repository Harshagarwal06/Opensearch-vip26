{{- define "kafka-avro-platform.name" -}}
kafka-avro-platform
{{- end -}}

{{- define "kafka-avro-platform.fullname" -}}
{{ include "kafka-avro-platform.name" . }}
{{- end -}}
