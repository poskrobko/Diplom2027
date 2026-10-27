import { useState } from 'react';
import { Anchor, Button, PasswordInput, Stack, TextInput } from '@mantine/core';
import { IconAt, IconLock, IconLogin } from '@tabler/icons-react';
import { zodResolver } from '@hookform/resolvers/zod';
import { useForm } from 'react-hook-form';
import { Link, useLocation, useNavigate } from 'react-router';
import { z } from 'zod';
import { useAuth } from '../../auth/AuthContext';
import { ActionError } from '../../components/states';
import { applyServerErrors } from '../../utils/forms';
import { AuthLayout } from './AuthLayout';

const schema = z.object({
  email: z.string().trim().min(1, 'Укажите email').email('Некорректный email'),
  password: z.string().min(1, 'Введите пароль'),
});
type FormValues = z.infer<typeof schema>;

export function LoginPage() {
  const { login } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const [error, setError] = useState<unknown>(null);
  const form = useForm<FormValues>({ resolver: zodResolver(schema), defaultValues: { email: '', password: '' } });

  const onSubmit = form.handleSubmit(async (values) => {
    setError(null);
    try {
      await login(values);
      const from = (location.state as { from?: string } | null)?.from;
      navigate(from ?? '/', { replace: true });
    } catch (e) {
      if (!applyServerErrors(e, form.setError, ['email', 'password'])) setError(e);
    }
  });

  return (
    <AuthLayout
      title="Вход"
      subtitle="Войдите, чтобы подбирать поездки и сохранять подборки."
      footer={
        <>
          Нет учётной записи?{' '}
          <Anchor component={Link} to="/register" fw={700}>
            Зарегистрируйтесь
          </Anchor>
        </>
      }
    >
      <form onSubmit={onSubmit} noValidate>
        <Stack gap="md">
          <ActionError error={error} />
          <TextInput
            label="Email"
            placeholder="name@example.by"
            leftSection={<IconAt size={18} />}
            autoComplete="email"
            {...form.register('email')}
            error={form.formState.errors.email?.message}
          />
          <PasswordInput
            label="Пароль"
            leftSection={<IconLock size={18} />}
            autoComplete="current-password"
            {...form.register('password')}
            error={form.formState.errors.password?.message}
          />
          <Button type="submit" size="md" loading={form.formState.isSubmitting} leftSection={<IconLogin size={18} />}>
            Войти
          </Button>
        </Stack>
      </form>
    </AuthLayout>
  );
}
