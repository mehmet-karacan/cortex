import { text, displayMessage } from './i18n'
import { Alert, Button, Checkbox, Form, Input, Modal, Select, Space } from 'antd'
import { useEffect, useRef, useState } from 'react'
import { api, queryPath } from './api'
import type { Row } from './grid'
import { Semantic } from './semantic'

type Profile = { id: string; label: string; target_key: string; resource_version: number }
type Target = { key: string; label: string; host: string; port: number; service: string; username: string; protocol: 'tcp' | 'tcps'; has_secret_reference: boolean }
type Scope = { status: string; version: string | null; schemas: string[]; object_types: string[]; visible_types: Record<string, string[]>; default_schema: string | null }
type SourceValues = { display_name: string; oracle_profile_id: string; schemas: string[]; object_types?: string[]; object_name?: string; check_minutes?: number }
type ProfileValues = { label: string; target_key: string; password?: string; use_configured_secret?: boolean }

const objectTypes: Record<string, string> = {
  get TABLE() { return text("cortex.fields.table") }, get VIEW() { return text("cortex.fields.database_view") }, get SEQUENCE() { return text("cortex.fields.sequence") }, get INDEX() { return text("cortex.fields.index") }, get SYNONYM() { return text("cortex.fields.synonym") },
  get PACKAGE() { return text("cortex.oraclesource.packageSpecification") }, get 'PACKAGE BODY'() { return text("cortex.oraclesource.packageBody") }, get PROCEDURE() { return text("cortex.oraclesource.procedure") }, get FUNCTION() { return text("cortex.oraclesource.function") },
  get TRIGGER() { return text("cortex.fields.trigger") },
}
const intervalOptions = [10, 15, 30, 60].map(value => ({ value, get label() { return value + " " + text("cortex.oraclesource.minutes") } }))
const modalStyles = { body: { maxHeight: 'calc(100dvh - 180px)', overflowY: 'auto' as const } }
const popupContainer = (trigger: HTMLElement) => trigger.parentElement ?? document.body
const projectRoute = (route: string, project: string) => queryPath(route, { project_id: project })

function ProfileDialog({ project, edit, close, saved }: {
  project: string; edit?: Profile; close: () => void; saved: (profile: Profile) => void
}) {
  const [form] = Form.useForm<ProfileValues>()
  const [targets, setTargets] = useState<Target[]>()
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const targetKey = Form.useWatch('target_key', form)
  const useReference = Form.useWatch('use_configured_secret', form)
  const target = targets?.find(item => item.key === targetKey)
  useEffect(() => {
    let active = true
    api<{ items: Target[] }>(projectRoute('/oracle/targets', project))
      .then(body => { if (active) setTargets(body.items) })
      .catch(reason => { if (active) setError(reason.message) })
    return () => { active = false }
  }, [project])

  async function save(values: ProfileValues) {
    if (!target || busy) return
    setBusy(true)
    setError('')
    try {
      const route = '/oracle/profiles' + (edit ? '/' + encodeURIComponent(edit.id) : '')
      const profile = await api<Profile>(projectRoute(route, project), {
        method: edit ? 'PUT' : 'POST',
        body: JSON.stringify({
          label: values.label.trim(), target_key: target.key,
          ...(values.use_configured_secret ? { use_configured_secret: true } : values.password ? { password: values.password } : {}),
          ...(edit && { expected_version: edit.resource_version }),
        }),
      })
      form.resetFields()
      saved(profile)
    } catch (reason) { setError((reason as Error).message) }
    finally { setBusy(false) }
  }

  return <Modal open centered title={edit ? text("cortex.oraclesource.editOracleProfile") : text("cortex.oraclesource.addOracleConnectionProfile")}
    okText={text("cortex.oraclesource.saveProfile")} cancelText={text("common.cancel")} mask={{ closable: false }} closable={!busy} onCancel={busy ? undefined : close}
    onOk={() => form.submit()} confirmLoading={busy} okButtonProps={{ disabled: !target }} styles={modalStyles}>
    {error && <Alert type="error" title={displayMessage(error)} role="alert" />}
    {targets?.length === 0 && <Alert type="warning" title={text("cortex.oraclesource.noApprovedOracleTargetIsDefinedForThisProject")} />}
    <Form form={form} layout="vertical" disabled={busy} onFinish={save} initialValues={{ label: edit?.label, target_key: edit?.target_key }}>
      <Form.Item name="label" label={text("cortex.oraclesource.profileName")} rules={[{ required: true, whitespace: true, max: 80 }]}>
        <Input />
      </Form.Item>
      <Form.Item name="target_key" label={text("cortex.oraclesource.approvedOracleTarget")} rules={[{ required: true }]}>
        <Select getPopupContainer={popupContainer} disabled={Boolean(edit)} loading={!targets && !error} virtual={false}
          onChange={() => form.setFieldsValue({ use_configured_secret: false, password: undefined })}
          options={targets?.map(item => ({ value: item.key, label: item.label }))} />
      </Form.Item>
      {target && <>
        <dl>
          <dt>{text("cortex.oraclesource.serverAndPort")}</dt><dd>{target.host}:{target.port}</dd>
          <dt>{text("cortex.oraclesource.serviceName")}</dt><dd>{target.service}</dd>
          <dt>{text("cortex.oraclesource.user")}</dt><dd>{target.username}</dd>
          <dt>{text("cortex.fields.label")}</dt><dd>{target.protocol === 'tcps' ? 'TCPS' : 'Oracle Net TCP'}</dd>
        </dl>
        {target.has_secret_reference && <Form.Item name="use_configured_secret" valuePropName="checked">
          <Checkbox>{text("cortex.oraclesource.useCredentialsConfiguredOnTheManagementServer")}</Checkbox>
        </Form.Item>}
        {!useReference && <Form.Item name="password" label={edit ? text("cortex.oraclesource.newPasswordOptional") : text("cortex.bitbucketprofile.password")}
          rules={[{ required: !edit, max: 4096 }]} preserve={false}>
          <Input.Password autoComplete="new-password" />
        </Form.Item>}
      </>}
    </Form>
  </Modal>
}

export function OracleSourceDialog({ project, edit, close, changed }: {
  project: string; edit?: Row; close: () => void; changed: () => void
}) {
  const [form] = Form.useForm<SourceValues>()
  const [profiles, setProfiles] = useState<Profile[]>()
  const [profileDialog, setProfileDialog] = useState<true | Profile>()
  const [scope, setScope] = useState<Scope>()
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [checking, setChecking] = useState(false)
  const generation = useRef(0)
  const profileId = Form.useWatch('oracle_profile_id', form)
  const selectedSchemas = Form.useWatch('schemas', form) ?? []
  const visibleTypes = new Set(selectedSchemas.flatMap(name => scope?.visible_types[name] ?? []))
  const profile = profiles?.find(item => item.id === profileId)
  useEffect(() => {
    let active = true
    api<{ items: Profile[] }>(projectRoute('/oracle/profiles', project))
      .then(body => { if (active) setProfiles(body.items) })
      .catch(reason => { if (active) setError(reason.message) })
    return () => { active = false }
  }, [project])
  useEffect(() => () => { generation.current++ }, [])

  function resetScope() {
    generation.current++
    setChecking(false)
    setScope(undefined)
    setError('')
    form.setFieldsValue({ schemas: [], object_types: [], object_name: undefined })
  }

  async function inspect() {
    if (!profile) return
    const request = ++generation.current
    setChecking(true)
    setError('')
    setScope(undefined)
    try {
      const route = '/oracle/profiles/' + encodeURIComponent(profile.id) + '/inspect'
      const result = await api<Scope>(projectRoute(route, project), { method: 'POST' })
      if (request !== generation.current) return
      setScope(result)
      const previous = form.getFieldValue('schemas') ?? []
      const available = previous.filter((value: string) => result.schemas.includes(value))
      form.setFieldValue('schemas', available.length ? available : result.default_schema ? [result.default_schema] : [])
    } catch (reason) {
      if (request === generation.current) setError((reason as Error).message)
    } finally { if (request === generation.current) setChecking(false) }
  }

  async function save(values: SourceValues) {
    if (scope?.status !== 'PASS' || busy) return
    setBusy(true)
    setError('')
    try {
      const route = '/sources/oracle' + (edit ? '/' + encodeURIComponent(String(edit.id)) : '')
      await api(projectRoute(route, project), {
        method: edit ? 'PUT' : 'POST',
        headers: edit ? { 'If-Match': String(edit.resource_version) } : undefined,
        body: JSON.stringify({ ...values, display_name: values.display_name.trim(),
          object_types: values.object_types?.length ? values.object_types : undefined,
          object_name: values.object_name || undefined, check_minutes: values.check_minutes ?? null }),
      })
      changed()
    } catch (reason) { setError((reason as Error).message) }
    finally { setBusy(false) }
  }

  return <>
    <Modal open centered title={<Semantic field="oracle_metadata" label={edit ? text("cortex.oraclesource.editOracleMetadataSource") : text("cortex.oraclesource.oracleLiveMetadataConnection")} />}
      okText={text("common.save")} cancelText={text("common.cancel")} mask={{ closable: false }} closable={!busy} onCancel={busy ? undefined : close}
      onOk={() => form.submit()} confirmLoading={busy} okButtonProps={{ disabled: checking || scope?.status !== 'PASS' }} styles={modalStyles}>
      {error && <Alert type="error" title={displayMessage(error)} role="alert" />}
      <Form form={form} layout="vertical" disabled={busy} onFinish={save} initialValues={{
        display_name: edit?.source_name, oracle_profile_id: edit?.oracle_profile_id,
        schemas: edit?.schemas, object_types: edit?.object_types, object_name: edit?.object_name,
        check_minutes: edit?.check_minutes ?? undefined,
      }}>
        <Form.Item name="display_name" label={text("cortex.fields.source_name")} rules={[{ required: true, whitespace: true, max: 80 }]}>
          <Input />
        </Form.Item>
        <Form.Item name="oracle_profile_id" label={text("cortex.oraclesource.oracleConnectionProfile")} rules={[{ required: true }]}>
          <Select getPopupContainer={popupContainer} loading={!profiles && !error} virtual={false} onChange={resetScope}
            options={profiles?.map(item => ({ value: item.id, label: item.label }))} />
        </Form.Item>
        <Space wrap className="source-controls">
          <Button onClick={() => setProfileDialog(true)}>{text("cortex.oraclesource.addConnectionProfile")}</Button>
          {profile && <Button onClick={() => setProfileDialog(profile)}>{text("cortex.oraclesource.editProfile")}</Button>}
          <Button disabled={!profile} loading={checking} onClick={() => void inspect()}>{text("cortex.oraclesource.testOracleConnection")}</Button>
        </Space>
        {scope && (scope.status === 'PASS'
          ? <Alert type="success" role="status" title={scope.version ? 'Oracle ' + scope.version + " " + text("cortex.oraclesource.connectionVerified") : text("cortex.oraclesource.oracleConnectionVerified")} />
          : <Alert type="warning" role="status" title={text("cortex.oraclesource.metadataAccessToApprovedSchemasCouldNotBeVerified")} />)}
        <Form.Item name="schemas" label={text("cortex.oraclesource.allowedSchemas")} rules={[{ required: true, message: text("cortex.oraclesource.selectAtLeastOneSchema") }]}>
          <Select getPopupContainer={popupContainer} mode="multiple" disabled={!scope?.schemas.length} virtual={false}
            options={scope?.schemas.map(value => ({ value, label: value }))} />
        </Form.Item>
        <Form.Item name="object_types" label={text("cortex.oraclesource.objectTypesOptional")}>
          <Select getPopupContainer={popupContainer} mode="multiple" disabled={scope?.status !== 'PASS'} virtual={false} placeholder={text("cortex.oraclesource.allSupportedTypes")}
            options={scope?.object_types.map(value => ({
              value, label: (objectTypes[value] ?? value) + (visibleTypes.has(value) ? '' : " " + text("cortex.oraclesource.noVisibleRecords")),
            }))} />
        </Form.Item>
        <Form.Item name="object_name" label={text("cortex.oraclesource.fullObjectNameOptional")} rules={[{ max: 128 }]}>
          <Input maxLength={128} />
        </Form.Item>
        <Form.Item name="check_minutes" label={text("cortex.oraclesource.updateCheck")}>
          <Select getPopupContainer={popupContainer} allowClear placeholder={text("cortex.oraclesource.manual")} options={intervalOptions} />
        </Form.Item>
      </Form>
    </Modal>
    {profileDialog && <ProfileDialog project={project} edit={profileDialog === true ? undefined : profileDialog}
      close={() => setProfileDialog(undefined)} saved={item => {
        resetScope()
        setProfiles(previous => [...(previous ?? []).filter(row => row.id !== item.id), item])
        form.setFieldValue('oracle_profile_id', item.id)
        setProfileDialog(undefined)
      }} />}
  </>
}
