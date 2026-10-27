import { useState } from 'react';
import { Anchor, Button, List, PasswordInput, Stack, Text, TextInput } from '@mantine/core';
import { IconAt, IconLock, IconUser, IconUserPlus } from '@tabler/icons-react';
import { zodResolver } from '@hookform/resolvers/zod';
import { useForm } from 'react-hook-form';
import { Link, useNavigate } from 'react-router';
import { z } from 'zod';
import { useAuth } from '../../auth/AuthContext';
import { ActionError } from '../../components/states';
import { applyServerErrors } from '../../utils/forms';
import { AuthLayout } from './AuthLayout';
import { ApiError } from '../../api/client';

// Правила пароля — контракт 03 §2: минимум 8 символов, хотя бы одна буква и одна цифра.
const schema = z
  .object({
    full_name: z.string().trim().min(2, 'Укажите имя и фамилию').max(120, 'Слишком длинное имя'),
    email: z.string().trim().min(1, 'Укажите email').email('Некорректный email'),
    password: z
      .string()
      .min(8, 'Пароль должен содержать не менее 8 символов')
      .regex(/\p{L}/u, 'Пароль должен содержать хотя бы одну букву')
      .regex(/\d/, 'Пароль должен содержать хотя бы одну цифру'),
    password2: z.string(),
  })
  .refine((v) => v.password === v.password2, { path: ['password2'], message: 'Пароли не совпадают' });
type FormValues = z.infer<typeof schema>;

export function RegisterPage() {
  const { register: signUp } = useAuth();
  const navigate = useNavigate();
  const [error, setError] = useState<unknown>(null);
  const form = useForm<FormValues>({
    resolver: zodResolver(schema),
    defaultValues: { full_name: '', email: '', password: '', password2: '' },
  });
  const errors = form.formState.errors;

  const onSubmit = form.handleSubmit(async ({ full_name, email, password }) => {
    setError(null);
    try {
      await signUp({ full_name, email, password });
      navigate('/preferences', { replace: true });
    } catch (e) {
      if (e instanceof ApiError && e.code === 'email_taken') {
        form.setError('email', { type: 'server', message: e.message });
        return;
      }
      if (!applyServerErrors(e, form.setError, ['full_name', 'email', 'password'])) setError(e);
    }
  });

  return (
    <AuthLayout
      title="Регистрация"
      subtitle="Создайте учётную запись туриста — это займёт минуту."
      footer={
        <>
          Уже зарегистрированы?{' '}
          <Anchor component={Link} to="/login" fw={700}>
            Войдите
          </Anchor>
        </>
      }
    >
      <form onSubmit={onSubmit} noValidate>
        <Stack gap="md">
          <ActionError error={error} />
          <TextInput
            label="Имя и фамилия"
            placeholder="Анна Иванова"
            leftSection={<IconUser size={18} />}
            autoComplete="name"
            {...form.register('full_name')}
            error={errors.full_name?.message}
          />
          <TextInput
            label="Email"
            placeholder="name@example.by"
            leftSection={<IconAt size={18} />}
            autoComplete="email"
            {...form.register('email')}
            error={errors.email?.message}
          />
          <PasswordInput
            label="Пароль"
            leftSection={<IconLock size={18} />}
            autoComplete="new-password"
            {...form.register('password')}
            error={errors.password?.message}
          />
          <PasswordInput
            label="Повторите пароль"
            leftSection={<IconLock size={18} />}
            autoComplete="new-password"
            {...form.register('password2')}
            error={errors.password2?.message}
          />
          <Text fz="sm" c="dimmed" component="div">
            Требования к паролю:
            <List size="sm" spacing={2} mt={4} c="dimmed">
              <List.Item>не менее 8 символов;</List.Item>
              <List.Item>хотя бы одна буква и одна цифра.</List.Item>
            </List>
          </Text>
          <Button type="submit" size="md" loading={form.formState.isSubmitting} leftSection={<IconUserPlus size={18} />}>
            Зарегистрироваться
          </Button>
        </Stack>
      </form>
    </AuthLayout>
  );
}
