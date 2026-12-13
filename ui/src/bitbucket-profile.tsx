import { Alert, Form, Input, Modal, Select } from 'antd'
import { useState } from 'react'
import { api } from './api'
import type { Row } from './grid'

type Profile = { label: string; base_url: string; username?: string; authentication: string; secret: string }
const methods = [
  { value: 'user_token', label: 'Kişisel Erişim Tokenı' },
  { value: 'project_token', label: 'Proje Tokenı' },
  { value: 'repository_token', label: 'Depo Tokenı' },
  { value: 'user_password', label: 'Kullanıcı Adı ve Parola' },
]

export function BitbucketConnection({ project, close, saved }: {
  project: string; close: () => void; saved: (profile: Row) => void
}) {
  const [form] = Form.useForm<Profile>()
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const password = Form.useWatch('authentication', form) === 'user_password'
  async function create(values: Profile) {
    setBusy(true)
    setError('')
    try {
      const profile = await api<Row>('/connections/bitbucket', { method: 'POST', body: JSON.stringify({
        project_id: project, ...values, base_url: values.base_url.trim(), username: values.username?.trim(),
      }) })
      saved(profile)
    } catch (failure) { setError((failure as Error).message) }
    finally { form.setFieldValue('secret', undefined); setBusy(false) }
  }
  return <Modal open title="Bitbucket Bağlantısı" centered confirmLoading={busy} onCancel={close}
    onOk={() => form.submit()} okText="Kaydet" cancelText="Vazgeç">
    {error && <Alert type="error" title={error} role="alert" />}
    <Form form={form} layout="vertical" initialValues={{ authentication: 'user_token' }}
      disabled={busy} onFinish={create}>
      <Form.Item name="label" label="Bağlantı Adı" rules={[{ required: true, max: 128, whitespace: true }]}><Input /></Form.Item>
      <Form.Item name="base_url" label="Bitbucket Adresi" rules={[{ required: true, max: 512 }]}>
        <Input autoComplete="off" inputMode="url" />
      </Form.Item>
      <Form.Item name="authentication" label="Kimlik Doğrulama" rules={[{ required: true }]}>
        <Select options={methods} onChange={() => form.setFieldValue('secret', undefined)} />
      </Form.Item>
      {password && <Form.Item name="username" label="Kullanıcı Adı" preserve={false} rules={[{ required: true, max: 128 }]}>
        <Input autoComplete="off" />
      </Form.Item>}
      <Form.Item name="secret" label={password ? 'Parola' : 'Erişim Tokenı'} rules={[{ required: true, max: 4096 }]}>
        <Input.Password autoComplete="new-password" visibilityToggle={false} />
      </Form.Item>
    </Form>
  </Modal>
}
