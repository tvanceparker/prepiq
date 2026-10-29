import * as Yup from 'yup';

export const tenantInfoSchema = Yup.object({
  name: Yup.string().trim().required('Restaurant name is required'),
  email: Yup.string().email('Invalid email').required('Email is required'),
  phone: Yup.string()
    .matches(/^\(\d{3}\) \d{3}-\d{4}$/, {
      message: 'Use a 10-digit phone number',
      excludeEmptyString: true,
    })
    .optional(),
  address: Yup.string().optional(),
  city: Yup.string().optional(),
  state: Yup.string().optional(),
  zip_code: Yup.string()
    .matches(/^\d{5}(-\d{4})?$/, { message: 'Invalid ZIP code format', excludeEmptyString: true })
    .optional(),
});
